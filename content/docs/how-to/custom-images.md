---
title: Build custom images from a recipe
description: Describe system extensions, kernel arguments and a board overlay once in an image recipe, build the image on your own machine with one docker run command, and get the same customization for every HeimdallOS version from the image-builder service.
weight: 30
verified: v1.15.0-heimdall.1, 2026-12-12
---
To add system extensions or kernel arguments to HeimdallOS, write them into an image recipe, a short YAML file without a HeimdallOS version, and build the image from it with the HeimdallOS imager: `docker run --rm -v "$PWD:/out" ghcr.io/heimdallos/imager:<version> --recipe /out/recipe.yaml iso`. The SHA-256 hash of the recipe is its ID. The same ID with another version gives the image with the same customization for that version, either from the imager of that version or from image-builder, a service that builds images on request and serves the installer as a container image for upgrades.

## Why recipes

A HeimdallOS node boots from images that the release builds: an ISO, disk images for clouds and an installer container image. Many clusters need more than that, for example the iSCSI tools for a storage driver or a serial console for virtual machines. Sidero Labs runs a public service, factory.talos.dev, that builds such images, but it builds only Talos images and needs a connection to that service for every build. HeimdallOS does not depend on it.

Recipes solve the same task with tools you run yourself:

- The imager of every HeimdallOS release builds an image from a recipe with one command, offline except for pulling the imager and the extension images, which you can mirror.
- A recipe names extensions, not image references. The catalog of HeimdallOS versions maps each name to an image pinned by digest, so the same recipe works for the next version without changes.
- image-builder, an Apache-2.0 service in [HeimdallOS/image-builder](https://github.com/HeimdallOS/image-builder), builds images on request inside your cluster, keeps them, signs them with cosign and serves the installer through an OCI registry endpoint. `talosctl upgrade --image` then needs only the recipe ID and the new version.

## Before you start

You need:

- Docker, or another container runtime with the same command line, to build locally.
- The HeimdallOS version to build. The imager reads recipes from v1.15.0-dev.9; the service builds every published version, because it passes the recipe to the imager as ordinary flags.
- For the service, a Kubernetes namespace where you can create a Deployment, a Role and Jobs.

## Write a recipe

A recipe lists what to add to the image. Every field is optional:

```yaml
extensions:            # names from the catalog
  - iscsi-tools
kernelArgs:            # added to the kernel command line, in this order
  - console=ttyS0
overlay:               # a board overlay, for single-board computers
  name: rpi_generic
meta:                  # values written to the META partition
  - key: 0x0a
    value: '{"externalIPs": ["192.0.2.10"]}'
```

The [catalog](https://github.com/HeimdallOS/image-builder/blob/main/recipe/catalog/catalog.yaml) lists the extension and overlay names and the image each name means for each HeimdallOS version. HeimdallOS does not build extensions yet, so the catalog lists extensions from siderolabs/extensions that contain no kernel modules: iscsi-tools, util-linux-tools, nfs-utils, qemu-guest-agent, tailscale and crun. The HeimdallOS kernel loads only modules signed with its own key, so extensions with modules join the catalog when HeimdallOS builds them.

The order of extensions and repeated names do not change the ID. Kernel arguments keep their order, because the kernel takes the last value of a repeated argument.

## Build an image on your machine

The imager prints the ID of a recipe without building anything. Mount the directory with the recipe at `/out`, where the imager also writes its output:

```console
$ docker run --rm -v "$PWD:/out" ghcr.io/heimdallos/imager:v1.15.0-dev.9 recipe id /out/recipe.yaml
15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384
```

To build, pass the recipe with `--recipe` and name the image kind: `iso`, `metal`, `installer`, a cloud platform such as `aws` or `nocloud`, or any other profile of the imager. The imager resolves the extension names with the catalog for its own version, prints the recipe ID and the installer tag that belongs to it, and builds:

```console
$ docker run --rm -v "$PWD:/out" ghcr.io/heimdallos/imager:v1.15.0-dev.9 --recipe /out/recipe.yaml iso
recipe ID: 15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384
installer tag for this recipe and version: installer:15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384-v1.15.0-dev.9
assembling the finalized profile...
...
  systemExtensions:
    - imageRef: ghcr.io/siderolabs/iscsi-tools:v0.2.0@sha256:5c887effab3457700938b66b4de1ebd89f1c5025f20fd3a07b095d2994eec0fa
...
    NAME          VERSION   AUTHOR
    iscsi-tools   v0.2.0    Sidero Labs
...
kernel command line: talos.platform=metal console=ttyS0 talos.halt_if_installed=1 slab_nomerge pti=on consoleblank=0 printk.devkmsg=on selinux=1 module.sig_enforce=1 proc_mem.force_override=never
...
ISO ready
output asset path: /out/metal-amd64.iso

$ sha256sum ./metal-amd64.iso
59fcd6336570f0b5f0ef1febdf21b5a1607d8136013cfa002eb82b93cf72caad  ./metal-amd64.iso
```

![Building an ISO from a recipe with the imager, played at three times the real speed](local-build.gif)

Recording: [local-build.cast](local-build.cast), made by the `record` workflow of image-builder on a HeimdallOS CI runner.

For `installer`, the imager writes `installer-amd64.tar`. Push it to your registry under the tag the imager printed, so that the tag says which recipe and version the installer contains, for example with `crane push installer-amd64.tar registry.example.com/installer:<recipe-id>-v1.15.0-dev.9`.

`--recipe` replaces the customization flags of the imager: it cannot be combined with `--system-extension-image`, `--extra-kernel-arg`, `--meta` or the overlay flags, because the recipe ID would then not describe the image.

## Get the same image for another version from the service

image-builder keeps recipes and builds images for any version on the first request. Each build runs as a Kubernetes Job with the imager of the requested version, pinned by digest; the Job has no service account token and sends its output back to the service over an internal port with a token valid for that build only. The service stores the result with a `build.json` that records the imager digest and the extension images, and signs it with cosign when signing is on.

### Deploy the service

The repository has a kustomization for a test instance: the service, a registry for installer images and a Role that lets the service manage Jobs in its own namespace. It keeps images in an `emptyDir` volume and does not sign, so use it for testing:

```console
$ git clone https://github.com/HeimdallOS/image-builder
$ kubectl apply -n image-builder -k image-builder/deploy/
```

The Service is of type ClusterIP, and the API has no authentication, so keep it inside your network. For production, store images in an S3 bucket with `--s3-endpoint` and `--s3-bucket`, and sign them with `--signing=key` and a cosign key in a Secret that you create; the [README](https://github.com/HeimdallOS/image-builder#signing) shows how.

### Request an image

Post the recipe once; the service answers with the same ID that the imager printed. Then ask for any image of any version by the ID. The session below asks the test instance in tenant-heimdall for the ISO of v1.15.0-heimdall.1, the version after the v1.15.0-dev.9 imager used for the local build, so the recipe moves to the next version without a change:

```console
$ export BUILDER=http://image-builder.tenant-heimdall.svc

$ curl -sS --data-binary @recipe.yaml $BUILDER/recipes
{"id":"15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384"}

$ ID=15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384

$ time curl -sS -o heimdallos.iso $BUILDER/image/$ID/v1.15.0-heimdall.1/iso

real	0m19.523s
user	0m0.024s
sys	0m0.508s

$ ls -lh heimdallos.iso
-rw-r--r--. 1 root root 342M Dec 12 13:14 heimdallos.iso
```

The first request builds the image and the next ones read it from the store. A request waits for the build for up to `--request-wait` (15 minutes by default) and then gets `202 Accepted` with `Retry-After`, while the build goes on. Other kinds work the same way: `/image/$ID/<version>/metal`, `/image/$ID/<version>/nocloud?arch=arm64`, and so on.

To boot machines over the network, point iPXE at the script of the recipe. The service builds the kernel, the initramfs with the extensions and the kernel command line of the recipe, and the script loads them from the service:

```console
$ curl -sS $BUILDER/pxe/$ID/v1.15.0-heimdall.1
#!ipxe
kernel http://image-builder.tenant-heimdall.svc/image/15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384/v1.15.0-heimdall.1/kernel?arch=amd64&platform=metal initrd=initramfs.xz talos.platform=metal console=ttyS0 slab_nomerge pti=on consoleblank=0 printk.devkmsg=on selinux=1 module.sig_enforce=1 proc_mem.force_override=never
initrd --name initramfs.xz http://image-builder.tenant-heimdall.svc/image/15b90b863589174a6cb583704b3ac03aaac6cbbef388cda0295e9e4adf558384/v1.15.0-heimdall.1/initramfs?arch=amd64&platform=metal
boot
```

The installer is served as an OCI image under `/installer/<recipe-id>:<version>`, so any OCI client can pull it. The end-to-end test of image-builder pulls it this way with `crane` and verifies its signature with `cosign`:

```console
$ crane manifest --insecure image-builder.tenant-heimdall.svc:80/installer/$ID:v1.15.0-heimdall.1 | jq -r '.manifests[] | .platform.architecture + " " + .digest'
amd64 sha256:edadece18b36d48273cef05b381aa64a710f7431200b9c959d8d27538ce7e697
```

To upgrade a node to the next version with the same customization, pass `<service-host>/installer/<recipe-id>:<new-version>` to `talosctl upgrade --image`. The nodes must trust the host of the service as a registry: with the plain-HTTP test instance, add a `RegistryMirrorConfig` for it, as in [Use registry mirrors, a pull-through cache and a private registry](/docs/how-to/registries/).

![Requesting the same recipe from the service for the next version, played at twice the real speed](service.gif)

Recording: [service.cast](service.cast), made in a pod of tenant-heimdall against the test instance.

## Check the result

Compare the ID the service returned with the one the imager printed: equal IDs mean the same recipe. To check what an image contains, boot it and read the console, or look at the profile the imager printed during the build: the end-to-end test of image-builder boots the ISO of this recipe in QEMU, and its console shows `[talos] [initramfs] enabling system extension iscsi-tools v0.2.0` and the kernel command line with `console=ttyS0`. On a running node, `talosctl get extensions` lists the extensions of the image it booted.

When the service signs images, check a signature with cosign against the public key of the service:

```console
$ curl -sSO $BUILDER/image/$ID/v1.15.0-heimdall.1/iso.bundle
$ cosign verify-blob --key cosign.pub --insecure-ignore-tlog --bundle iso.bundle heimdallos.iso
```

## Undo

A recipe changes nothing on a running node until you install or upgrade from an image built from it. To go back to the images of the release, upgrade with the installer of the release, `ghcr.io/heimdallos/installer:<version>`. Remove the test instance of the service with `kubectl delete -n image-builder -k image-builder/deploy/`; it keeps recipes and images only in `emptyDir` volumes, so nothing remains.

## Troubleshooting

**`the catalog has no extension named "zfs"`.** The name is not in the catalog for this version. The error lists the names the catalog knows:

```console
$ printf 'extensions:\n  - zfs\n' | curl -sS --data-binary @- $BUILDER/recipes
{"error":"invalid request: the catalog has no extension named \"zfs\"; known extensions: crun, iscsi-tools, nfs-utils, qemu-guest-agent, tailscale, util-linux-tools"}
```

**`extension "<name>" has no image for HeimdallOS <version>`.** The extension exists, but no catalog entry covers this version, for example a version older than the first catalog entry. Build a version that the catalog covers, or pass your own catalog to the imager with `--extensions-catalog`.

**`--recipe cannot be combined with --system-extension-image`.** The same holds for `--extra-kernel-arg`, `--meta` and the overlay flags. Move those values into the recipe.

**`recipe <id> is not stored; POST it to /recipes first`.** The service does not know the recipe. Post it again; the test instance keeps recipes in an `emptyDir` volume and forgets them when its pod restarts.

**`build Job <name> could not create its pod: exceeded quota`.** The namespace of the service has no room for a build. Lower `--job-cpu` and `--job-memory`, or raise the quota. The service reports this two minutes after it creates the Job.

## Frequently asked questions

### Is the recipe ID the same everywhere?

Yes. The imager, the service and `image-builder recipe id` use the same Go module, `github.com/HeimdallOS/image-builder/recipe`, to put a recipe into its canonical form, a compact JSON document with sorted keys, and hash it. Comments, key order, the order of extensions and the YAML or JSON syntax do not change the ID.

### What happens to my recipe when an extension gets a new version?

The recipe stays the same. The catalog entry of the old extension image gets an upper bound on the HeimdallOS version, and a new entry starts at the next release. Entries for released versions never change, so an old version builds the same image as before, and the same recipe ID gives the new extension image on the new version.

### Can I use an extension that is not in the catalog?

Pass your own catalog with `--extensions-catalog <file>` to the imager. The file has the format of [catalog.yaml](https://github.com/HeimdallOS/image-builder/blob/main/recipe/catalog/catalog.yaml): every image must be pinned by digest. The ID of a recipe does not depend on the catalog, so keep the custom catalog next to the recipe.

### Are the images reproducible?

Yes, for the same recipe, version and imager. The imager image sets `SOURCE_DATE_EPOCH` to the commit time of its release, and every build of the service records the imager digest, the extension images and the SHA-256 of the result in a `build.json` next to the image. The end-to-end test of image-builder builds the same ISO on two separate service instances and compares the hashes.

### Does the service need access to the internet?

It pulls the imager and the extension images from their registries. Mirror them into your own registry and point the nodes of the service at the mirror to run it without internet access.
