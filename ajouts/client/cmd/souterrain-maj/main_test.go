//go:build linux

// ajouts/client/cmd/souterrain-maj/main_test.go
package main

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

// Le test exige l'outil signer et la clé privée correspondant à la clé racine
// intégrée : variables TEST_SIGNER, TEST_CLE_ARTEFACT et TEST_CLES (dossier keys/).
func serveur(t *testing.T, version, contenuVersion string, alterer bool) *maj {
	t.Helper()
	signer, cle, cles := os.Getenv("TEST_SIGNER"), os.Getenv("TEST_CLE_ARTEFACT"), os.Getenv("TEST_CLES")
	if signer == "" {
		t.Skip("TEST_SIGNER non défini")
	}
	web := t.TempDir()
	nom := nomArchive(version)

	var tampon bytes.Buffer
	gz := gzip.NewWriter(&tampon)
	tw := tar.NewWriter(gz)
	for fichier, texte := range map[string]string{
		nomPrincipal: "#!/bin/sh\necho " + contenuVersion + "\n",
		nomMaj:       "#!/bin/sh\necho maj " + contenuVersion + "\n",
		"../intrus":  "non",
	} {
		_ = tw.WriteHeader(&tar.Header{Name: fichier, Mode: 0o755, Size: int64(len(texte)), Typeflag: tar.TypeReg})
		_, _ = tw.Write([]byte(texte))
	}
	_ = tw.Close()
	_ = gz.Close()

	archive := filepath.Join(web, nom)
	if err := os.WriteFile(archive, tampon.Bytes(), 0o644); err != nil {
		t.Fatal(err)
	}
	if s, err := exec.Command(signer, "sign-artifact", "--artifact-key-file", cle, "--artifact-file", archive).CombinedOutput(); err != nil {
		t.Fatalf("signature : %v %s", err, s)
	}
	if alterer {
		_ = os.WriteFile(archive, append(tampon.Bytes(), 'x'), 0o644)
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/version", func(w http.ResponseWriter, _ *http.Request) { _, _ = w.Write([]byte(version)) })
	mux.Handle("/f/", http.StripPrefix("/f/", http.FileServer(http.Dir(web))))
	mux.Handle("/sig/keys/", http.StripPrefix("/sig/keys/", http.FileServer(http.Dir(cles))))
	mux.Handle("/sig/tag/v"+version+"/", http.StripPrefix("/sig/tag/v"+version+"/", http.FileServer(http.Dir(web))))
	s := httptest.NewServer(mux)
	t.Cleanup(s.Close)

	ok := func() error { return nil }
	return &maj{
		urlVersion: s.URL + "/version", urlFichier: s.URL + "/f/%[2]s?v=%[1]s", urlCles: s.URL + "/sig",
		dossier: t.TempDir(), redemarrer: ok, enMarche: ok,
	}
}

func installer(t *testing.T, m *maj, version string) {
	t.Helper()
	if err := os.WriteFile(filepath.Join(m.dossier, nomPrincipal), []byte("#!/bin/sh\necho "+version+"\n"), 0o755); err != nil {
		t.Fatal(err)
	}
}

func installee(t *testing.T, m *maj) string {
	t.Helper()
	v, err := versionDe(context.Background(), filepath.Join(m.dossier, nomPrincipal))
	if err != nil {
		t.Fatal(err)
	}
	return v.String()
}

func TestPremiereInstallation(t *testing.T) {
	m := serveur(t, "1.2.0", "1.2.0", false)
	fait, err := m.executer(context.Background())
	if err != nil || !fait || installee(t, m) != "1.2.0" {
		t.Fatalf("fait=%v err=%v", fait, err)
	}
	if _, err := os.Stat(filepath.Join(filepath.Dir(m.dossier), "intrus")); err == nil {
		t.Fatal("un fichier est sorti du dossier")
	}
}

func TestMiseAJour(t *testing.T) {
	m := serveur(t, "1.2.0", "1.2.0", false)
	installer(t, m, "1.1.0")
	if fait, err := m.executer(context.Background()); err != nil || !fait || installee(t, m) != "1.2.0" {
		t.Fatalf("fait=%v err=%v", fait, err)
	}
	restes, _ := filepath.Glob(filepath.Join(m.dossier, ".souterrain-maj-*"))
	if len(restes) != 0 {
		t.Fatal("dossier temporaire non supprimé")
	}
}

func TestDejaAJour(t *testing.T) {
	m := serveur(t, "1.2.0", "1.2.0", false)
	installer(t, m, "1.2.0")
	if fait, err := m.executer(context.Background()); err != nil || fait {
		t.Fatalf("fait=%v err=%v", fait, err)
	}
}

func TestFichierAltereRefuse(t *testing.T) {
	m := serveur(t, "1.2.0", "1.2.0", true)
	installer(t, m, "1.1.0")
	_, err := m.executer(context.Background())
	if err == nil || !strings.Contains(err.Error(), "signature refusée") || installee(t, m) != "1.1.0" {
		t.Fatalf("err=%v", err)
	}
}

func TestVieilleArchiveRefusee(t *testing.T) {
	m := serveur(t, "1.2.0", "1.0.0", false)
	installer(t, m, "1.1.0")
	if _, err := m.executer(context.Background()); err == nil || installee(t, m) != "1.1.0" {
		t.Fatalf("err=%v", err)
	}
}

func TestRetourEnArriere(t *testing.T) {
	m := serveur(t, "1.2.0", "1.2.0", false)
	installer(t, m, "1.1.0")
	m.enMarche = func() error { return errors.New("service arrêté") }
	_, err := m.executer(context.Background())
	if err == nil || !strings.Contains(err.Error(), "ancienne remise") || installee(t, m) != "1.1.0" {
		t.Fatalf("err=%v", err)
	}
}

func TestEtatDuService(t *testing.T) {
	ancien := depot
	depot = "a/b"
	defer func() { depot = ancien }()
	for etat, attendu := range map[string]bool{"Running": true, "Stopped": false} {
		m, err := nouvelle(t.TempDir())
		if err != nil {
			t.Fatal(err)
		}
		script := "#!/bin/sh\necho \"Souterrain service status: " + etat + "\" >&2\n"
		if err := os.WriteFile(filepath.Join(m.dossier, nomPrincipal), []byte(script), 0o755); err != nil {
			t.Fatal(err)
		}
		if ok := m.enMarche() == nil; ok != attendu {
			t.Fatalf("%s : %v", etat, ok)
		}
	}
}
