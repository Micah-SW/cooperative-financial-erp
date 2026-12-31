package ops

import (
	"bytes"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"
)

type queue struct {
	root *os.Root
	box  cipher.AEAD
}
type assignment struct {
	Branch    string            `json:"branch"`
	Officer   string            `json:"officer"`
	Templates map[string]string `json:"templates"`
	Origin    string            `json:"origin"`
}
type delivery struct {
	Branch   string `json:"branch"`
	Officer  string `json:"officer"`
	Event    string `json:"event"`
	Template string `json:"template"`
	Subject  string `json:"subject"`
}

var uuidPattern = regexp.MustCompile("^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")
var pending = regexp.MustCompile("^[a-f0-9]{32}[.]pending$")

func (q queue) write(name string, v any) error {
	b, e := json.Marshal(v)
	if e != nil {
		return e
	}
	sealed := q.box.Seal(nil, nil, b, []byte(name))
	temp := "part-" + rand.Text()
	f, e := q.root.OpenFile(temp, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return e
	}
	defer q.root.Remove(temp)
	_, e = f.Write(sealed)
	if e == nil {
		e = f.Sync()
	}
	closeErr := f.Close()
	if e != nil {
		return e
	}
	if closeErr != nil {
		return closeErr
	}
	// Publish atomically without overwriting another process's delivery.
	return q.root.Link(temp, name)
}
func (q queue) read(name string, v any) error {
	f, e := q.root.Open(name)
	if e != nil {
		return e
	}
	defer f.Close()
	b, e := io.ReadAll(io.LimitReader(f, 2<<20))
	if e != nil {
		return e
	}
	plain, e := q.box.Open(nil, nil, b, []byte(name))
	if e != nil || json.Unmarshal(plain, v) != nil {
		return errors.New("queue authentication failed")
	}
	return nil
}
func contact(origin string, input, output any) error {
	u, e := url.Parse(origin)
	if e != nil || u.Hostname() == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || u.Path != "" ||
		(u.Scheme != "https" && !(u.Scheme == "http" && (u.Hostname() == "127.0.0.1" || u.Hostname() == "::1"))) {
		return errors.New("use an HTTPS origin or explicit loopback")
	}
	token := os.Getenv("ERP_BRANCH_TOKEN")
	if token == "" {
		return errors.New("ERP_BRANCH_TOKEN required")
	}
	method := "GET"
	var body io.Reader
	if input != nil {
		method = "POST"
		data, err := json.Marshal(input)
		if err != nil {
			return err
		}
		body = bytes.NewReader(data)
	}
	req, e := http.NewRequest(method, origin+"/api/v1/field/stages/branch", body)
	if e != nil {
		return errors.New("invalid origin")
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("Content-Type", "application/json")
	client := http.Client{Timeout: 15 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	resp, e := client.Do(req)
	if e != nil {
		return errors.New("connection failed, retry later")
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("ERP returned HTTP %d", resp.StatusCode)
	}
	b, e := io.ReadAll(io.LimitReader(resp.Body, (1<<20)+1))
	if e != nil || len(b) > 1<<20 || json.Unmarshal(b, output) != nil {
		return errors.New("invalid ERP reply")
	}
	return nil
}
func Gateway(args []string, w io.Writer) error { return gateway(args, w, os.Stdin) }
func gateway(args []string, w io.Writer, in io.Reader) error {
	f := flag.NewFlagSet("gateway", flag.ContinueOnError)
	dir := f.String("dir", "", "dedicated private queue directory")
	mode := f.String("action", "status", "init, add, status or sync")
	base := f.String("url", "", "trusted ERP origin for init and sync")
	template := f.String("template", "", "workflow UUID for add")
	if e := parse(f, args); e != nil {
		return e
	}
	key, e := hex.DecodeString(os.Getenv("ERP_QUEUE_KEY"))
	if e != nil || len(key) != 32 || *dir == "" {
		return errors.New("set ERP_QUEUE_KEY to 32 random bytes in hex and specify -dir")
	}
	block, e := aes.NewCipher(key)
	if e != nil {
		return e
	}
	box, e := cipher.NewGCMWithRandomNonce(block)
	if e != nil {
		return e
	}
	if *mode == "init" {
		if e := os.MkdirAll(*dir, 0700); e != nil {
			return e
		}
	}
	root, e := os.OpenRoot(*dir)
	if e != nil {
		return e
	}
	defer root.Close()
	q := queue{root, box}
	var a assignment
	origin := strings.TrimSuffix(*base, "/")
	if *mode == "init" {
		if e := contact(origin, nil, &a); e != nil {
			return e
		}
		if !uuidPattern.MatchString(a.Officer) || !uuidPattern.MatchString(a.Branch) || len(a.Templates) == 0 {
			return errors.New("no eligible assignment or templates")
		}
		a.Origin = origin
		if e := q.write("assignment", a); e != nil {
			return e
		}
		return emit(w, a)
	}
	if e := q.read("assignment", &a); e != nil {
		return e
	}
	switch *mode {
	case "add":
		if !uuidPattern.MatchString(*template) || a.Templates[*template] == "" {
			return errors.New("choose a template from status")
		}
		raw, e := io.ReadAll(io.LimitReader(in, 1025))
		s := strings.TrimSpace(string(raw))
		if e != nil || len(raw) > 1024 || !utf8.Valid(raw) || utf8.RuneCountInString(s) < 5 || utf8.RuneCountInString(s) > 200 {
			return errors.New("provide 5 to 200 characters on stdin")
		}
		id := make([]byte, 16)
		if _, e := rand.Read(id); e != nil {
			return e
		}
		msg := delivery{a.Branch, a.Officer, hex.EncodeToString(id), *template, s}
		if e := q.write(msg.Event+".pending", msg); e != nil {
			return e
		}
		return emit(w, map[string]string{"queued": msg.Event})
	case "status", "sync":
	default:
		return errors.New("unknown gateway action")
	}
	if *mode == "sync" && origin != a.Origin {
		return errors.New("origin must match enrollment")
	}
	folder, e := root.Open(".")
	if e != nil {
		return e
	}
	defer folder.Close()
	names, e := folder.Readdirnames(-1)
	if e != nil {
		return e
	}
	ids := []string{}
	failures := 0
	for _, name := range names {
		if !pending.MatchString(name) {
			continue
		}
		id := strings.TrimSuffix(name, ".pending")
		ids = append(ids, id)
		if *mode == "status" {
			continue
		}
		if err := q.deliver(a, name, id, w); err != nil {
			fmt.Fprintf(w, "held %s: %v\n", id, err)
			failures++
		}
	}
	if *mode == "status" {
		return emit(w, map[string]any{"assignment": a, "pending": ids})
	}
	if failures > 0 {
		return fmt.Errorf("%d deliveries pending review or retry", failures)
	}
	return nil
}
func (q queue) deliver(a assignment, name, id string, w io.Writer) error {
	var msg delivery
	if e := q.read(name, &msg); e != nil {
		return e
	}
	if msg.Event != id || msg.Branch != a.Branch || msg.Officer != a.Officer {
		return errors.New("assignment mismatch")
	}
	var ack struct{ ID, Event string }
	if e := contact(a.Origin, msg, &ack); e != nil {
		return e
	}
	if ack.Event != id || !uuidPattern.MatchString(ack.ID) {
		return errors.New("invalid receipt")
	}
	// A crash before removal causes an idempotent retry on the same event.
	if e := emit(w, ack); e != nil {
		return e
	}
	return q.root.Remove(name)
}
