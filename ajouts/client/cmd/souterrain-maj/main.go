//go:build linux

// ajouts/client/cmd/souterrain-maj/main.go
//
// souterrain-maj met à jour Souterrain sous Linux (Raspberry Pi, Debian, NAS
// Synology). NetBird ne gère les mises à jour automatiques que sous Windows et
// macOS ; ce programme applique la même vérification de signature.
//
// Il est lancé chaque jour par une minuterie systemd. Il remplace les fichiers
// seulement si la signature est valable, et remet l'ancienne version si le
// service ne redémarre pas.
package main

import (
	"archive/tar"
	"compress/gzip"
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"

	goversion "github.com/hashicorp/go-version"

	"github.com/netbirdio/netbird/client/internal/updater/downloader"
	"github.com/netbirdio/netbird/client/internal/updater/reposign"
)

const (
	nomPrincipal = "souterrain"
	nomMaj       = "souterrain-maj"
	tailleMax    = 300 << 20 // garde-fou à l'extraction
)

// depot est fixé à la compilation : -X main.depot=compte/depot
var depot string

type maj struct {
	urlVersion string // fichier texte contenant la dernière version
	urlFichier string // %s = version, %s = nom de l'archive
	urlCles    string // clés publiques et signatures
	dossier    string // où sont installés les programmes
	attente    time.Duration

	redemarrer func() error
	enMarche   func() error
}

func nouvelle(dossier string) (*maj, error) {
	if depot == "" {
		return nil, errors.New("programme compilé sans adresse de dépôt")
	}
	m := &maj{
		urlVersion: "https://github.com/" + depot + "/releases/latest/download/version",
		urlFichier: "https://github.com/" + depot + "/releases/download/v%s/%s",
		urlCles:    "https://raw.githubusercontent.com/" + depot + "/main/signatures",
		dossier:    dossier,
		attente:    15 * time.Second,
	}
	m.redemarrer = func() error {
		_, err := m.service("restart")
		return err
	}
	m.enMarche = func() error {
		// « service status » réussit même à l'arrêt : c'est le texte qui compte.
		sortie, err := m.service("status")
		if err == nil && !strings.Contains(sortie, "Running") {
			err = fmt.Errorf("le service ne tourne pas : %s", sortie)
		}
		return err
	}
	return m, nil
}

func (m *maj) service(action string) (string, error) {
	ctx, annuler := context.WithTimeout(context.Background(), time.Minute)
	defer annuler()
	brut, err := exec.CommandContext(ctx, filepath.Join(m.dossier, nomPrincipal), "service", action).CombinedOutput()
	sortie := strings.TrimSpace(string(brut))
	if err != nil {
		return sortie, fmt.Errorf("service %s : %w (%s)", action, err, sortie)
	}
	return sortie, nil
}

func versionDe(ctx context.Context, programme string) (*goversion.Version, error) {
	ctx, annuler := context.WithTimeout(ctx, 30*time.Second)
	defer annuler()
	sortie, err := exec.CommandContext(ctx, programme, "version").Output()
	if err != nil {
		return nil, fmt.Errorf("lire la version de %s : %w", programme, err)
	}
	return goversion.NewVersion(strings.TrimSpace(string(sortie)))
}

func nomArchive(version string) string {
	arch := runtime.GOARCH
	if arch == "arm" {
		arch = "armv7"
	}
	return fmt.Sprintf("%s_%s_linux_%s.tar.gz", nomPrincipal, version, arch)
}

// executer renvoie true si une nouvelle version a été installée.
func (m *maj) executer(ctx context.Context) (bool, error) {
	brut, err := downloader.DownloadToMemory(ctx, m.urlVersion, 100)
	if err != nil {
		return false, fmt.Errorf("lire la dernière version : %w", err)
	}
	cible, err := goversion.NewVersion(strings.TrimSpace(string(brut)))
	if err != nil {
		return false, fmt.Errorf("version publiée illisible : %w", err)
	}

	principal := filepath.Join(m.dossier, nomPrincipal)
	_, errStat := os.Stat(principal)
	dejaInstalle := errStat == nil
	if dejaInstalle {
		actuelle, err := versionDe(ctx, principal)
		if err == nil && actuelle.GreaterThanOrEqual(cible) {
			fmt.Printf("Déjà à jour (%s).\n", actuelle)
			return false, nil
		}
	}

	// Dans le dossier d'installation : le remplacement final est alors instantané.
	tmp, err := os.MkdirTemp(m.dossier, ".souterrain-maj-")
	if err != nil {
		return false, err
	}
	defer os.RemoveAll(tmp)

	nom := nomArchive(cible.String())
	archive := filepath.Join(tmp, nom)
	fmt.Printf("Téléchargement de la version %s…\n", cible)
	if err := downloader.DownloadToFile(ctx, downloader.DefaultRetryDelay, fmt.Sprintf(m.urlFichier, cible, nom), archive); err != nil {
		return false, fmt.Errorf("télécharger %s : %w", nom, err)
	}

	verif, err := reposign.NewArtifactVerify(m.urlCles)
	if err != nil {
		return false, err
	}
	if err := verif.Verify(ctx, cible.String(), archive); err != nil {
		return false, fmt.Errorf("signature refusée, rien n'a été installé : %w", err)
	}

	if err := extraire(archive, tmp); err != nil {
		return false, fmt.Errorf("extraire l'archive : %w", err)
	}
	// Une archive ancienne, même bien signée, ne doit pas passer pour la nouvelle.
	recue, err := versionDe(ctx, filepath.Join(tmp, nomPrincipal))
	if err != nil {
		return false, err
	}
	if !recue.Equal(cible) {
		return false, fmt.Errorf("version reçue %s au lieu de %s", recue, cible)
	}

	return true, m.remplacer(tmp, dejaInstalle)
}

func (m *maj) remplacer(tmp string, dejaInstalle bool) error {
	principal := filepath.Join(m.dossier, nomPrincipal)
	ancien := principal + ".ancien"
	if dejaInstalle {
		_ = os.Remove(ancien)
		if err := os.Link(principal, ancien); err != nil {
			return fmt.Errorf("sauvegarder l'ancienne version : %w", err)
		}
	}
	if err := os.Rename(filepath.Join(tmp, nomPrincipal), principal); err != nil {
		return err
	}

	if dejaInstalle {
		if err := m.verifierService(); err != nil {
			if errRetour := os.Rename(ancien, principal); errRetour != nil {
				return errors.Join(err, fmt.Errorf("retour en arrière impossible : %w", errRetour))
			}
			return errors.Join(fmt.Errorf("nouvelle version défaillante, ancienne remise : %w", err), m.redemarrer())
		}
	}
	return os.Rename(filepath.Join(tmp, nomMaj), filepath.Join(m.dossier, nomMaj))
}

func (m *maj) verifierService() error {
	if err := m.redemarrer(); err != nil {
		return err
	}
	time.Sleep(m.attente)
	return m.enMarche()
}

// extraire ne sort que les deux programmes attendus, jamais d'autre chemin.
func extraire(archive, dossier string) error {
	f, err := os.Open(archive)
	if err != nil {
		return err
	}
	defer f.Close()
	gz, err := gzip.NewReader(f)
	if err != nil {
		return err
	}
	attendus := map[string]bool{nomPrincipal: false, nomMaj: false}
	lecteur := tar.NewReader(gz)
	for {
		entete, err := lecteur.Next()
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			return err
		}
		if _, ok := attendus[entete.Name]; !ok || entete.Typeflag != tar.TypeReg {
			continue
		}
		if entete.Size > tailleMax {
			return fmt.Errorf("%s trop volumineux", entete.Name)
		}
		if err := ecrire(filepath.Join(dossier, entete.Name), lecteur); err != nil {
			return err
		}
		attendus[entete.Name] = true
	}
	for nom, vu := range attendus {
		if !vu {
			return fmt.Errorf("%s absent de l'archive", nom)
		}
	}
	return nil
}

func ecrire(chemin string, source io.Reader) error {
	f, err := os.OpenFile(chemin, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o755)
	if err != nil {
		return err
	}
	if _, err := io.Copy(f, source); err != nil {
		f.Close()
		return err
	}
	return f.Close()
}

func main() {
	dossier := flag.String("dossier", "/usr/local/bin", "dossier d'installation")
	flag.Parse()

	m, err := nouvelle(*dossier)
	if err == nil {
		ctx, annuler := context.WithTimeout(context.Background(), 20*time.Minute)
		defer annuler()
		var fait bool
		fait, err = m.executer(ctx)
		if err == nil && fait {
			fmt.Println("Souterrain est installé et à jour.")
		}
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "Échec :", err)
		os.Exit(1)
	}
}
