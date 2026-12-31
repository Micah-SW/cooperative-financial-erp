package ops

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

func TestGateway(t *testing.T) {
	const id = "12345678-1234-1234-1234-123456789012"
	var mu sync.Mutex
	var saved delivery
	attempts := 0
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer fixture" || r.URL.Path != "/api/v1/field/stages/branch" {
			w.WriteHeader(403)
			return
		}
		if r.Method == "GET" {
			emit(w, assignment{id, id, map[string]string{id: "Check pump"}, ""})
			return
		}
		mu.Lock()
		defer mu.Unlock()
		var d delivery
		if json.NewDecoder(r.Body).Decode(&d) != nil || d.Subject != "Inspect pump" {
			t.Error("bad body")
		}
		attempts++
		switch attempts {
		case 1:
			saved = d
			c, _, e := w.(http.Hijacker).Hijack()
			if e != nil {
				t.Error(e)
				return
			}
			c.Close()
		case 2:
			emit(w, map[string]string{"id": id, "event": "wrong"})
		case 3:
			w.WriteHeader(409)
		default:
			if saved != d {
				t.Error("retry changed")
			}
			emit(w, map[string]string{"id": id, "event": d.Event})
		}
	}))
	defer srv.Close()
	dir := t.TempDir()
	call := func(action string) error {
		return gateway([]string{"-action", action, "-dir", dir, "-url", srv.URL, "-template", id}, io.Discard, strings.NewReader("Inspect pump"))
	}
	key := strings.Repeat("ab", 32)
	t.Setenv("ERP_QUEUE_KEY", key)
	t.Setenv("ERP_BRANCH_TOKEN", "fixture")
	if err := call("init"); err != nil {
		t.Fatal(err)
	}
	if call("init") == nil {
		t.Fatal("overwritten assignment")
	}
	t.Setenv("ERP_BRANCH_TOKEN", "")
	if err := call("add"); err != nil {
		t.Fatal(err)
	}
	files, _ := filepath.Glob(filepath.Join(dir, "*.pending"))
	if len(files) != 1 {
		t.Fatal(files)
	}
	raw, _ := os.ReadFile(files[0])
	if bytes.Contains(raw, []byte("Inspect pump")) {
		t.Fatal("plaintext")
	}
	t.Setenv("ERP_QUEUE_KEY", strings.Repeat("11", 32))
	if call("status") == nil {
		t.Fatal("wrong key")
	}
	t.Setenv("ERP_QUEUE_KEY", key)
	t.Setenv("ERP_BRANCH_TOKEN", "fixture")
	for range 3 {
		if call("sync") == nil {
			t.Fatal("lost pending request")
		}
	}
	if e := call("sync"); e != nil {
		t.Fatal(e)
	}
	if _, e := os.Stat(files[0]); !os.IsNotExist(e) {
		t.Fatal("still queued")
	}
	if e := call("add"); e != nil {
		t.Fatal(e)
	}
	files, _ = filepath.Glob(filepath.Join(dir, "*.pending"))
	if err := os.WriteFile(files[0], []byte("tampered"), 0600); err != nil {
		t.Fatal(err)
	}
	if call("sync") == nil {
		t.Fatal("tamper")
	}
	mu.Lock()
	defer mu.Unlock()
	if attempts != 4 {
		t.Fatal(attempts)
	}
}
func TestOrigin(t *testing.T) {
	for _, bad := range []string{"http://public.example", "https://user@host", "https://host/path"} {
		if contact(bad, nil, nil) == nil {
			t.Fatal(bad)
		}
	}
}
