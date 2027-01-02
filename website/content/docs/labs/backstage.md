---
title: "Backstage · Web Server"
description: "Install, configure, design and consume a Golden Path."
weight: 32
---

[Backstage plugin v0.5.0](https://github.com/iacstack/backstage-plugin-iacstack/releases/tag/v0.5.0) is available separately. Compatibility with Controller 0.9.2 has not been verified. Check permissions before enabling actions.

**Historical exercise · Plugin 0.3.0 with Controller 0.8.5.** Compatibility with 0.9.2 remains unverified. Use an existing Backstage host. The EKS exercise used a disposable host with Dex and PostgreSQL, manual sync and separate identities. Keep your corporate authentication and database.

**Studio → Git → Infrastructure Catalog → Git → Sync → Argo**

## 1. Platform · install the pair

Use a test host with the new frontend and backend, Auth, Catalog, Permission and Scaffolder. The exercise used Node 24. Check React and router peers, build and rollback in the host. From its root, use GitHub CLI, Yarn and sha256sum. Stop on any checksum error.

```bash
PKG=$(mktemp -d)
gh release download v0.3.0 --repo iacstack/backstage-plugin-iacstack --dir "$PKG"
(cd "$PKG" && sha256sum --strict -c SHA256SUMS)
yarn --cwd packages/app add "file:$PKG/iacstack-backstage-plugin-iacstack-0.3.0.tgz"
yarn --cwd packages/backend add "file:$PKG/iacstack-backstage-plugin-iacstack-backend-0.3.0.tgz"
```

Register the frontend once in createApp features unless auto-discovered. Before backend.start(), add both backend registrations. Keep the existing Scaffolder.

```tsx
import iacstack from '@iacstack/backstage-plugin-iacstack';
```

```ts
backend.add(import('@iacstack/backstage-plugin-iacstack-backend'));
backend.add(import('@iacstack/backstage-plugin-iacstack-backend/scaffolder'));
```

Rebuild the host, sign in and open `/iacstack`. Check browser history and the Infrastructure tab on an authorized entity. See [installation](https://github.com/iacstack/backstage-plugin-iacstack/blob/v0.3.0/docs/install.md) for host integration.

## 2. Platform · connect repositories and destination

1. Give the backend and Scaffolder the same protected configuration. Set up your SCM integration to read modules, tags and proposals and write proposal branches and PRs only in approved repositories. Protect base branches, task data and actions. Check readback of the exact head, changed files and bytes. Keep credentials out of the frontend.
2. Start from the [versioned overlay](https://github.com/iacstack/backstage-plugin-iacstack/blob/v0.3.0/examples/golden-path-085/app-config.yaml). Replace all example values. Set the catalog ID, source and module repository. Start with `registry.entries: []` and three `registry.bindings` for the web roots. For each, set repository, path, release tag, exact revision, engine argo and existing workflow alias. Verify the tag resolves to that commit.
3. Set the protected GitOps repository, branch, cluster and namespace. Verify the [web lab prerequisites]({{< relref "/docs/labs/web-server" >}}), nativeRuntime v0.8.5, ControllerClaimV1, artifact digests, installed CRD schemas and workflow profiles. Never copy illustrative digests.
4. Map corporate users and verified groups to host permissions and matching grants. Separate iacstack.design and iacstack.consume. Keep the reviewer independent. The squad needs separate scoped fleet, detail, topology and execution reads. Catalog grants alone provide no operational access. Verify access with separate sessions.

## 3. Designer · build Web Server from an empty catalog

Open **IaC Stack → Golden Path Studio**. Confirm zero offerings and three sources. Select **New offering**, choose the binding, v1, Continuous and native-json-v1. Add the following fields.

| Step | Inputs | Public outputs |
|---|---|---|
| VPC | cidr (string, 10.42.0.0/16) | vpc_id, subnet_id (string), security_group_ids (array) |
| EC2 | instance_type (string, t3.micro), vpc_id, subnet_id, security_group_ids | instance_id (string), host_vars (object) |
| NGINX | instance_id, host_vars, listen_port (integer, 80) | BUILD_ID (metadata only) |

For each offering select **Preview files → Submit for review**. A reviewer checks schema, source and CI. After merge, register the merged commit and SHA-256 of the exact bytes including final newline. In a clean catalog checkout, for example:

```bash
git rev-parse HEAD
git show HEAD:offerings/vpc/v1.yaml > "$PKG/vpc.yaml" && sha256sum "$PKG/vpc.yaml"
```

Reload both services and confirm three entries. **New Golden Path → Add offerings**. Name the steps vpc, ec2 and nginx. In EC2 select **Depends on → vpc** and map the three VPC outputs by name. In NGINX select ec2 and map instance_id and host_vars. Leave port 80 fixed. Expose only CIDR and instance type beside the instance name.

**Preview as squad** and inspect the three manifests. Submit the blueprint for independent review. After merge pin the blueprint with all three children in requires, allow exact catalogVersions and enable those versions on the target. For upgrades review a new version and refresh child and parent pins. Retire old grants deliberately. Retain protects existing resources when a file is removed.

## 4. Squad · request and follow the service

1. In **Infrastructure Catalog → Web Server → Request** select the authorized destination. Name the request web, confirm the CIDR and select t3.micro. Preview all three YAML files. Compare dependsOn, typed inputRefs, paths and namespace with the lab. Submit for review and follow the Scaffolder task to the PR.
2. The reviewer compares the diff and current destination with the preview and checks for naming collisions before merge. The operator then checks out the merged revision and manually syncs only those three files as in lab step 3. Merge alone did not initiate sync.
3. After observation, bind the operational reader to current UIDs, generations and integration hashes in scopes. In **Operations** open each stack, its execution and topology. Expect EC2 and NGINX to wait. The authorized operator reviews each artifact privately and approves the corresponding Plan ID separately. The squad keeps read access only.
4. Match BUILD_ID to the final attempt. Follow the lab to check HTTP 200 and exact HTML over SSM, then clean up in reverse order.

[EKS]({{< relref "/docs/eks-labs/s3" >}}) · [Ansible]({{< relref "/docs/reference/ansible-argo" >}}) · [Web server lab]({{< relref "/docs/labs/web-server" >}}) · [Backstage]({{< relref "/docs/labs/backstage" >}})
