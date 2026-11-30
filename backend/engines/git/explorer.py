import base64
import subprocess

from fastapi import HTTPException
from engines.git.repositories import get_repository


MAX_FILE_SIZE = 2 * 1024 * 1024


def execute(repo, *args):
    try:
        result = subprocess.run(
            ["git", "--git-dir", repo["disk_path"], *args],
            capture_output=True,
            check=True,
            timeout=30,
        )
        return result.stdout
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Git operation timed out")
    except subprocess.CalledProcessError:
        raise HTTPException(404, "Git object or reference not found")


def resolve(repo, ref):
    if not ref or len(ref) > 255:
        raise HTTPException(400, "Invalid reference")

    return execute(
        repo,
        "rev-parse",
        "--verify",
        "--end-of-options",
        ref + "^{commit}",
    ).decode().strip()


def validate_path(path):
    if len(path) > 2048:
        raise HTTPException(400, "Path too long")

    if path.startswith("/") or "\x00" in path:
        raise HTTPException(400, "Invalid path")

    if any(p in {".", ".."} for p in path.split("/")):
        raise HTTPException(400, "Invalid path")

    return path.strip("/")


def references(repo, namespace):
    output = execute(
        repo,
        "for-each-ref",
        "--format=%(refname:short)%00%(objectname)",
        namespace,
    ).decode()

    result = []

    for line in output.splitlines():
        name, commit = line.split("\x00", 1)
        result.append({
            "name": name,
            "object": commit,
        })

    return result


def tree(repo, ref, path=""):
    commit = resolve(repo, ref)
    path = validate_path(path)

    target = f"{commit}:{path}" if path else commit

    output = execute(repo, "ls-tree", "-z", target)

    entries = []

    for record in output.split(b"\x00"):
        if not record:
            continue

        metadata, name = record.split(b"\t", 1)
        mode, kind, object_id = metadata.decode().split()

        filename = name.decode("utf-8", errors="replace")

        entries.append({
            "name": filename,
            "path": f"{path}/{filename}" if path else filename,
            "type": kind,
            "mode": mode,
            "object": object_id,
        })

    entries.sort(
        key=lambda item: (
            item["type"] != "tree",
            item["name"].lower(),
        )
    )

    return {
        "ref": ref,
        "commit": commit,
        "path": path,
        "entries": entries,
    }


def file_content(repo, ref, path):
    commit = resolve(repo, ref)
    path = validate_path(path)

    if not path:
        raise HTTPException(400, "File path required")

    target = f"{commit}:{path}"

    kind = execute(repo, "cat-file", "-t", target).decode().strip()

    if kind != "blob":
        raise HTTPException(400, "Requested object is not a file")

    size = int(execute(repo, "cat-file", "-s", target))

    if size > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds preview limit")

    content = execute(repo, "cat-file", "blob", target)

    try:
        text = content.decode("utf-8")
        if "\x00" in text:
            raise UnicodeError("Binary content")

        encoding = "utf-8"
    except UnicodeError:
        text = base64.b64encode(content).decode()
        encoding = "base64"

    return {
        "path": path,
        "ref": ref,
        "commit": commit,
        "size": size,
        "encoding": encoding,
        "content": text,
    }


def commits(repo, ref, limit=30, offset=0):
    commit = resolve(repo, ref)

    output = execute(
        repo,
        "log",
        f"--max-count={limit}",
        f"--skip={offset}",
        "-z",
        "--format=%H%x00%h%x00%an%x00%ae%x00%aI%x00%s",
        commit,
    ).decode("utf-8", errors="replace")

    fields = output.rstrip("\x00").split("\x00")

    result = []

    for i in range(0, len(fields), 6):
        row = fields[i:i + 6]

        if len(row) != 6:
            continue

        result.append({
            "sha": row[0],
            "short_sha": row[1],
            "author": row[2],
            "email": row[3],
            "date": row[4],
            "message": row[5],
        })

    return result


def commit_detail(repo, ref):
    sha = resolve(repo, ref)

    metadata = execute(
        repo,
        "show",
        "-s",
        "--format=%H%x00%P%x00%an%x00%ae%x00%aI%x00%B",
        sha,
    ).decode("utf-8", errors="replace").split("\x00", 5)

    changes = execute(
        repo,
        "diff-tree",
        "--root",
        "--no-commit-id",
        "--name-status",
        "-r",
        "-z",
        "--no-renames",
        sha,
    ).decode("utf-8", errors="replace")

    fields = changes.rstrip("\x00").split("\x00")
    files = []

    for i in range(0, len(fields) - 1, 2):
        files.append({
            "status": fields[i],
            "path": fields[i + 1],
        })

    return {
        "sha": metadata[0],
        "parents": metadata[1].split(),
        "author": metadata[2],
        "email": metadata[3],
        "date": metadata[4],
        "message": metadata[5].strip(),
        "files": files,
    }


def commit_diff(repo, ref):
    sha = resolve(repo, ref)

    content = execute(
        repo,
        "show",
        "--format=",
        "--no-ext-diff",
        "--no-color",
        "--no-textconv",
        sha,
        "--",
    )

    limit = 512 * 1024

    return {
        "sha": sha,
        "truncated": len(content) > limit,
        "diff": content[:limit].decode(
            "utf-8", errors="replace"
        ),
    }
