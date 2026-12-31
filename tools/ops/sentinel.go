package ops

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"
)

type Config struct {
	Base, Disk, Daily, Vault string
	MinMiB                   uint64
	Age                      time.Duration
}

func options(f *flag.FlagSet) *Config {
	c := new(Config)
	f.StringVar(&c.Base, "url", "http://127.0.0.1:8000", "ERP base URL")
	f.StringVar(&c.Disk, "disk", ".", "filesystem to measure")
	f.StringVar(&c.Daily, "daily", "", "daily backup directory")
	f.StringVar(&c.Vault, "vault", "", "vault directory to check for readable entries")
	f.Uint64Var(&c.MinMiB, "min-mib", 512, "minimum available MiB")
	f.DurationVar(&c.Age, "max-age", 26*time.Hour, "maximum backup age")
	return c
}

type Check struct {
	Name   string
	OK     bool
	Detail string
}
type Report struct {
	At        time.Time
	LatencyMS int64
	Checks    []Check
	Failures  int
}

func (r *Report) add(name string, ok bool, detail string) {
	r.Checks = append(r.Checks, Check{name, ok, detail})
	if !ok {
		r.Failures++
	}
}
func (c Config) Probe(ctx context.Context) (Report, error) {
	u, e := url.Parse(c.Base)
	if e != nil || u.Hostname() == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || (u.Scheme != "https" && u.Scheme != "http") || c.Age <= 0 {
		return Report{}, errors.New("invalid endpoint or backup age")
	}
	r := Report{At: time.Now().UTC()}
	client := http.Client{Timeout: 5 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	req, e := http.NewRequestWithContext(ctx, "GET", strings.TrimRight(c.Base, "/")+"/api/v1/health", nil)
	if e != nil {
		return r, errors.New("invalid endpoint")
	}
	resp, e := client.Do(req)
	var h struct {
		Status              string
		Database, Migration struct{ Status string }
	}
	valid := false
	status := 0
	if e == nil {
		defer resp.Body.Close()
		status = resp.StatusCode
		b, err := io.ReadAll(io.LimitReader(resp.Body, 65537))
		valid = err == nil && len(b) <= 65536 && json.Unmarshal(b, &h) == nil && (status == 200 || status == 503)
	}
	r.LatencyMS = time.Since(r.At).Milliseconds()
	r.add("API", valid && status == 200 && h.Status == "healthy", fmt.Sprintf("HTTP %d / %d ms", status, r.LatencyMS))
	r.add("Database", valid && h.Database.Status == "connected", "via ERP health")
	r.add("Schema", valid && h.Migration.Status == "up_to_date", "migration head")
	free, err := Free(c.Disk)
	r.add("Storage", err == nil && free>>20 >= c.MinMiB, fmt.Sprintf("%d MiB free", free>>20))
	if c.Vault != "" {
		d, err := os.Open(c.Vault)
		if err == nil {
			_, err = d.ReadDir(1)
			d.Close()
		}
		r.add("Vault", err == nil, "directory populated")
	}
	if c.Daily != "" {
		entries, err := os.ReadDir(c.Daily)
		var latest time.Time
		for _, d := range entries {
			if !strings.HasPrefix(d.Name(), "coop_erp_backup_") || !strings.HasSuffix(d.Name(), ".sql.gz.enc") {
				continue
			}
			info, x := d.Info()
			if x == nil && info.Mode().IsRegular() && info.Size() > 0 && info.ModTime().After(latest) {
				latest = info.ModTime()
			}
		}
		age := r.At.Sub(latest)
		detail := "no encrypted archive"
		if !latest.IsZero() {
			detail = age.Round(time.Second).String() + " old"
		}
		r.add("Backup", err == nil && !latest.IsZero() && age >= 0 && age <= c.Age, detail)
	}
	return r, nil
}
func Sentinel(args []string, w io.Writer) error {
	f := flag.NewFlagSet("sentinel", flag.ContinueOnError)
	c := options(f)
	asJSON := f.Bool("json", false, "machine output")
	if err := parse(f, args); err != nil {
		return err
	}
	r, err := c.Probe(context.Background())
	if err != nil {
		return err
	}
	if *asJSON {
		if err := emit(w, r); err != nil {
			return err
		}
	} else {
		for _, x := range r.Checks {
			state := "OK"
			if !x.OK {
				state = "ALERT"
			}
			fmt.Fprintf(w, "%-12s %-7s %s\n", x.Name, state, x.Detail)
		}
	}
	if r.Failures > 0 {
		return errors.New("sentinel alerts active")
	}
	return nil
}
