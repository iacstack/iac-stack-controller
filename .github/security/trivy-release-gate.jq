# Temporary acceptance for the official OpenTofu 1.13.11 binary.
# Review these entries when the runner moves to a newer OpenTofu version.
def opentofu_1_13_11:
  {
    "CVE-2026-116587": ["github.com/go-jose/go-jose/v4", "v4.1.4"],
    "CVE-2026-56864": ["golang.org/x/mod", "v0.39.0"],
    "CVE-2026-56865": ["golang.org/x/mod", "v0.39.0"],
    "CVE-2026-78661": ["golang.org/x/net", "v0.57.0"],
    "CVE-2026-78669": ["golang.org/x/net", "v0.57.0"],
    "CVE-2026-84445": ["google.golang.org/grpc", "v1.83.1"]
  };

# Temporary acceptance for the vulnerable dependency bundled by upstream.
def accepted_compress($timestamp):
  $timestamp < ("2027-01-16T00:00:00Z" | fromdateiso8601)
  and .VulnerabilityID == "CVE-2026-116591"
  and .PkgName == "github.com/klauspost/compress"
  and .InstalledVersion == "v1.19.2";

def accepted($binary):
  $image_target == "runner-opentofu"
  and $engine_version == "1.13.11"
  and $binary == "usr/local/bin/tofu"
  and .Severity == "HIGH"
  and ((opentofu_1_13_11[.VulnerabilityID] == [.PkgName, .InstalledVersion]) or accepted_compress(now));

[
  .Results[]? | .Target as $binary | .Vulnerabilities[]? |
  select(.Severity == "CRITICAL" or (.Severity == "HIGH" and (.FixedVersion // "") != "")) |
  {
    binary: $binary,
    id: .VulnerabilityID,
    package: .PkgName,
    installed: .InstalledVersion,
    accepted: accepted($binary)
  }
] | {accepted: map(select(.accepted)), blocking: map(select(.accepted | not))}
