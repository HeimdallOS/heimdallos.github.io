---
title: KubeStaticPodConfig
description: "KubeStaticPodConfig configures a pod definition to be run as a static pod by the kubelet."
generated_from: https://github.com/HeimdallOS/heimdall/blob/cac505f7eaa9fa209298ffbef167b059c0d74aec/website/content/v1.15/reference/configuration/kubernetes/kubestaticpodconfig.md
---
<!-- Generated from HeimdallOS/heimdall by scripts/import-reference.py. Licensed under MPL-2.0. Do not edit by hand. -->

{{< highlight yaml >}}
apiVersion: v1alpha1
kind: KubeStaticPodConfig
name: nginx # Name of the static pod.
# Static pods can be used to run components which should be started before the Kubernetes control plane is up.
pod:
    apiVersion: v1
    kind: Pod
    metadata:
        name: nginx
    spec:
        containers:
            - image: nginx
              name: nginx
{{< /highlight >}}


| Field | Type | Description | Value(s) |
|-------|------|-------------|----------|
|`name` |string |Name of the static pod.  | |
|`pod` |Unstructured |Static pods can be used to run components which should be started before the Kubernetes control plane is up.<br>Talos doesn't validate the pod definition.<br>Updates to this field can be applied without a reboot.<br><br>See https://kubernetes.io/docs/tasks/configure-pod-container/static-pod/.  | |
