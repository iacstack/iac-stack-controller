package controller

import (
	"fmt"
	"net/url"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
)

type PlatformConfig struct {
	Namespace       string        `json:"namespace"`
	Revision        string        `json:"configRevision"`
	History         HistoryConfig `json:"history"`
	OutputContracts struct {
		Enabled       bool     `json:"enabled"`
		CheckerImages []string `json:"checkerImages"`
	} `json:"outputContracts"`
	Composition struct {
		Enabled      bool            `json:"enabled"`
		Sources      []CatalogSource `json:"sources"`
		PolicyDigest string          `json:"policyDigest"`
		Policy       string          `json:"policy"`
	} `json:"composition"`
}
type HistoryConfig struct {
	Enabled     bool `json:"enabled"`
	MaxEntries  int  `json:"maxEntries"`
	MaxAgeHours int  `json:"maxAgeHours"`
}
type CatalogSource struct {
	ID             string         `json:"id"`
	Mode           string         `json:"mode"`
	Root           string         `json:"root"`
	Commit         string         `json:"commit"`
	CredentialFile string         `json:"credentialFile,omitempty"`
	Entries        []CatalogEntry `json:"entries"`
}
type CatalogEntry struct {
	Name         string   `json:"name"`
	Version      string   `json:"version"`
	Digest       string   `json:"digest"`
	Path         string   `json:"path"`
	Namespace    string   `json:"namespace"`
	Visibility   []string `json:"visibility"`
	ConsumeGrant string   `json:"consumeGrant"`
	Workflows    []string `json:"workflows"`
	AllowDestroy bool     `json:"allowDestroy,omitempty"`
}

var commitPattern = regexp.MustCompile("^[a-f0-9]{40}$")
var templateVersion = regexp.MustCompile("^(0|[1-9][0-9]*)[.](0|[1-9][0-9]*)[.](0|[1-9][0-9]*)$")
var packageDigest = regexp.MustCompile("^sha256:[a-f0-9]{64}$")

func (p PlatformConfig) enabled() bool {
	return p.History.Enabled || p.OutputContracts.Enabled || p.Composition.Enabled
}
func (p PlatformConfig) validate() error {
	if !p.enabled() {
		return nil
	}
	bad := fmt.Errorf("invalid platform configuration")
	if validName("installation", p.Namespace, true) != nil || p.Revision == "" {
		return bad
	}
	if h := p.History; h.MaxAgeHours < 0 || h.MaxAgeHours > 720 || h.MaxEntries < 0 || h.MaxEntries > 32 {
		return bad
	}
	for _, v := range p.OutputContracts.CheckerImages {
		if !imageDigest.MatchString(v) {
			return bad
		}
	}
	c := p.Composition
	if !c.Enabled {
		return nil
	}
	if !grantDigest.MatchString(c.PolicyDigest) || len(c.Sources) == 0 || validName("admission policy", c.Policy, false) != nil {
		return bad
	}
	versions := map[string]string{}
	grants := map[string]bool{}
	for _, s := range c.Sources {
		if !commitPattern.MatchString(s.Commit) || s.ID == "" || len(s.Entries) == 0 {
			return bad
		}
		switch s.Mode {
		case "Mounted":
			if !filepath.IsAbs(s.Root) || s.CredentialFile != "" {
				return bad
			}
		case "HTTPS":
			u, err := url.Parse(s.Root)
			if err != nil || u.Scheme != "https" || u.Hostname() == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || !strings.HasSuffix(u.Path, "/"+s.Commit) || s.CredentialFile != "" && !filepath.IsAbs(s.CredentialFile) {
				return bad
			}
		default:
			return bad
		}
		for _, e := range s.Entries {
			key := e.Name + "/" + e.Version
			if validName("name", e.Name, true) != nil || !templateVersion.MatchString(e.Version) || !packageDigest.MatchString(e.Digest) || validName("ns", e.Namespace, true) != nil || e.Path != "catalog/"+key+"/template.yaml" || len(e.Workflows) == 0 || slices.Contains(e.Workflows, "") || e.ConsumeGrant == "" || len(e.Visibility) == 0 {
				return bad
			}
			if versions[key] != "" && versions[key] != e.Digest+s.Commit || grants[key+"/"+e.Namespace] {
				return bad
			}
			versions[key] = e.Digest + s.Commit
			grants[key+"/"+e.Namespace] = true
			for _, audience := range e.Visibility {
				if validName("audience", audience, false) != nil {
					return bad
				}
			}
		}
	}
	return nil
}
