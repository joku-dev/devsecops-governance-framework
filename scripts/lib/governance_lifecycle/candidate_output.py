"""Publish diagnostic candidates without changing their input files or a signed installation."""
import os
from pathlib import Path
import secrets
import stat

from .contracts import ROOT, require


def destination(output, *, inputs=(), exclusive=False):
    """Check the destination before reading evidence and again before publication."""
    output = Path(output)
    require(not output.is_symlink(), "Candidate output must not be a symbolic link")
    target = output.parent.resolve() / output.name
    require(target.name not in ("", ".", ".."), "Candidate output must be a file")
    require(all(target != Path(path).resolve() for path in inputs), "Output cannot overwrite adapter inputs")
    # On a case-insensitive filesystem another spelling can name the same root.
    if not target.is_relative_to(ROOT):
        require(not any(p.exists() and p.samefile(ROOT) for p in target.parents),
                "Use the canonical repository path")
    if target.is_relative_to(ROOT):
        require(not (ROOT / ".axiom-package-manifest.json").exists(),
                "Write diagnostics outside the signed installation")
        allowed = [ROOT / "generated/reports/lifecycle-candidates"]
        if not exclusive:
            allowed.append(ROOT / "docs/examples/lifecycle-candidates")
        require(any(folder in target.parents for folder in allowed), "Use a dedicated diagnostic output path")
    try:
        info = target.lstat()
    except FileNotFoundError:
        return target
    if exclusive:
        raise FileExistsError(target)
    require(not any(target.samefile(path) for path in inputs), "Output cannot overwrite adapter inputs")
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and os.access(target, os.W_OK),
            "Candidate output must be a writable regular file without aliases")
    return target


def publish(target, payload, *, inputs=(), exclusive=False):
    """Stage complete bytes alongside the destination. Never open an existing output for truncation."""
    require(destination(target, inputs=inputs, exclusive=exclusive) == target, "Candidate path changed")
    target.parent.mkdir(parents=True, exist_ok=True)
    directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        require(os.path.samestat(os.fstat(directory), target.parent.stat()), "Candidate directory changed")
        name = ".candidate-" + secrets.token_hex(16)
        fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            require(destination(target, inputs=inputs, exclusive=exclusive) == target, "Candidate path changed")
            require(os.path.samestat(os.fstat(directory), target.parent.stat()), "Candidate directory changed")
            if exclusive:
                # A concurrent GitHub capture must never replace a completed capture.
                os.link(name, target.name, src_dir_fd=directory, dst_dir_fd=directory)
            else:
                os.replace(name, target.name, src_dir_fd=directory, dst_dir_fd=directory)
                name = None
        finally:
            if name is not None:
                os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)
