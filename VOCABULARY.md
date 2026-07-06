# Technical Vocabulary (Whisper biasing)

These are the daily technical/DevOps keywords we prime Whisper with so it does not
mishear jargon as common-word homophones (e.g. "push", "git", "SSH", "pull request").

**Source of truth:** `config.py` → `_VOCAB`. This file is a portable, platform-neutral
mirror so the list can be copied straight into another install (e.g. the Windows port)
without carrying the Python logic. Keep the two in sync when either changes.

> **Budget note:** Whisper truncates the priming prompt past ~224 tokens (it keeps the
> *tail*), so this is a **curated** list, not a dump. Add the names, tools and acronyms
> you actually say; trim ones you never use to stay in budget.

Order matters — keep the categories and terms in this sequence.

## git
git, GitHub, GitLab, commit, push, pull, fetch, clone, fork, merge, rebase, branch, checkout, pull request, revert

## containers
Docker, container, image, registry, Kubernetes, kubectl, pod, cluster, namespace

## cicd_cloud
CI/CD, pipeline, deploy, rollback, Terraform, Jenkins, AWS, Lambda, serverless

## networking
SSH, HTTP, HTTPS, TCP, UDP, DNS, port, localhost, proxy, load balancer, firewall, VPN

## web_api
API, REST, GraphQL, endpoint, webhook, JSON, YAML, token

## languages
Python, JavaScript, TypeScript, Rust, Go, React, Node, FastAPI

## data
SQL, PostgreSQL, MySQL, MongoDB, Redis, Kafka, database, query, schema

## cs_devops
algorithm, hash table, async, await, thread, regex, logs, nginx, bash, sudo

---

### How it is consumed

`config.py` flattens every category (in order) into a single string:

```
INITIAL_PROMPT = "Software engineering and DevOps dictation. Terms: " + <all terms> + "."
```

which is passed to the transcriber as Whisper's `initial_prompt` (see `transcriber.py`).
On the Windows port, reproduce the same `_VOCAB` dict / `INITIAL_PROMPT` and pass it to
whichever Whisper wrapper you use there — the vocabulary is OS-independent.
