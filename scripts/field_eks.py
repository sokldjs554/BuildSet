"""Existing approved test deployment only. No apply, writes, rollout or in-cluster execution."""

import json, re, selectors, subprocess, time
from contextlib import contextmanager


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def capture(*cmd):
    return subprocess.check_output(
        cmd, stderr=subprocess.DEVNULL, text=True, timeout=25
    ).strip()


def rollout(dep, image):
    spec, status = dep["spec"], dep["status"]
    n = spec.get("replicas", 1)
    require(
        n > 0
        and dep["metadata"]["generation"] == status.get("observedGeneration")
        and all(
            status.get(k) == n
            for k in (
                "replicas",
                "updatedReplicas",
                "availableReplicas",
                "readyReplicas",
            )
        ),
        "rollout",
    )
    c = spec["template"]["spec"]["containers"]
    require([r["image"] for r in c if r["name"] == "workstation"] == [image], "image")


@contextmanager
def tunnel(kube):
    with subprocess.Popen(
        [*kube, "port-forward", "--address=127.0.0.1", "service/buildset", ":80"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            with selectors.DefaultSelector() as poll:
                poll.register(proc.stdout, selectors.EVENT_READ)
                limit = time.monotonic() + 20
                while poll.select(max(0, limit - time.monotonic())):
                    line = proc.stdout.readline()
                    if not line or time.monotonic() > limit:
                        break
                    match = re.match(rb"Forwarding from 127\.0\.0\.1:(\d+) -> ", line)
                    if match:
                        yield int(match[1])
                        return
                raise ValueError("forward")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()


def run(args, sha, probe):
    require(
        all(
            v and not v.startswith("-")
            for v in (
                args.context,
                args.namespace,
                args.cluster,
                args.region,
                args.image,
            )
        ),
        "parameters",
    )
    require(capture("kubectl", "config", "current-context") == args.context, "context")
    kube = ["kubectl", "--context", args.context, "--namespace", args.namespace]
    info = json.loads(capture(*kube, "config", "view", "--minify", "-o", "json"))[
        "clusters"
    ][0]["cluster"]
    require(
        not any(
            info.get(k)
            for k in ("proxy-url", "insecure-skip-tls-verify", "tls-server-name")
        ),
        "kube-transport",
    )
    endpoint = capture(
        "aws",
        "eks",
        "describe-cluster",
        "--name",
        args.cluster,
        "--region",
        args.region,
        "--query",
        "cluster.endpoint",
        "--output",
        "text",
        "--no-cli-pager",
    )
    require(endpoint.startswith("https://") and info["server"] == endpoint, "endpoint")

    def check():
        d = json.loads(capture(*kube, "get", "deployment/buildset", "-o", "json"))
        rollout(d, args.image)
        return d["metadata"]["uid"], d["metadata"]["generation"]

    before = check()
    with tunnel(kube) as port:
        result = probe(port, sha)
    require(check() == before, "rollout")
    return dict(**result, endpoint_match=True, rollout_ready=True, image_match=True)
