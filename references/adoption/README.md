# Preview kit for workflow/v1 on 0.8.5

Use a dedicated, reviewed HTTPS Git kit per target. Native profiles and plan
PVCs cannot resume an older alias or state. Only the platform manages the
kit, workflow, PVC and image.

1. From examples/orchestration/v1 at v0.8.5 copy governed.py and
   workflow/{runner.py,policy.py} into the kit with the same relative paths.
   Copy guard/ from this revision alongside workflow/. Preserve license notices.
2. Set workflow/platform.json to an object keyed by the sourceRef.repository
   alias in the stack. Each value contains repository (approved HTTPS Git URL),
   modules (array of approved relative paths), and environment (string).
   Pin the root by full commit. The security-group root calls the public
   module by commit. Its complete example would add unrelated resources.
   Verify the provider lock against the signed 5.89.0 release.
3. At kit root create approved.json from the reviewed target independently of
   submitted intents. Include exactly namespace, stack, sourceRef and inputs
   (preserve JSON types) plus backend, tool, engine, name and serviceAccount
   from the chosen RECIPE. Match account, region and VPC to the approved
   identity. Never include credentials or generate approval from a running
   stack. Approve the full kit commit before registration.
4. In the extended runner include internal/cli/generator/checkout.py
   from v0.8.5 verbatim at /opt/iacstack/checkout.py, read-only. Require Git,
   CA certificates, Python 3.11+, kubectl, iacstack 0.8.5 and the tool version
   in RECIPE. Use an immutable image digest, non-root user, private writable
   /tmp and POSIX work volume, and a compatible security context. No runner
   image is distributed by this preview. Each stage calls checkout.py with
   the generated phase. It fetches the pinned guard and standard scripts.
5. Restrict credentials, execution definitions and approvals. Retain plan
   receipts and never retry after an uncertain claim. Test the exact image,
   catalog and volumes in isolation before use. Never share a state prefix
   or work volume between installations.
