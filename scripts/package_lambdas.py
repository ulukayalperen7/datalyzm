"""Build deterministic, x86_64 Linux Lambda zip files from the uv lockfile."""

import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
PACKAGES = {"api": ("backend", "shared"), "analyzer": ("functions", "shared")}
ZIP_LIMIT = 50 * 1024 * 1024
UNZIPPED_LIMIT = 250 * 1024 * 1024


def uv(*args):
    subprocess.run(["uv", *args], cwd=ROOT, check=True)


def build(target, source_roots, scratch):
    work = scratch / target
    work.mkdir()
    requirements = work / "requirements.txt"
    site = work / "site"
    uv("export", "--locked", "--no-dev", "--group", target, "--no-emit-project",
       "--format", "requirements-txt", "--quiet", "--output-file", str(requirements))
    uv("pip", "install", "--target", str(site), "--python-version", "3.13",
       "--python-platform", "x86_64-manylinux_2_28", "--only-binary", ":all:",
       "--require-hashes", "-r", str(requirements))

    files = {
        file.relative_to(site).as_posix(): file for file in site.rglob("*")
        if file.is_file() and "__pycache__" not in file.parts
        and file.suffix != ".pyc" and file.relative_to(site).parts[0] != "bin"
    }
    for package in source_roots:
        for file in (ROOT / package).rglob("*.py"):
            files[file.relative_to(ROOT).as_posix()] = file

    elf_count = 0
    size = 0
    for name, file in files.items():
        if file.suffix in {".dll", ".pyd"}:
            raise RuntimeError(f"Windows binary in {target}: {name}")
        if file.suffix == ".so":
            with file.open("rb") as binary:
                header = binary.read(20)
            if header[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<H", header, 18)[0] != 62:
                raise RuntimeError(f"Expected a Linux x86_64 ELF library: {name}")
            elf_count += 1
        size += file.stat().st_size
    if not elf_count or size > UNZIPPED_LIMIT:
        raise RuntimeError(f"{target} has an invalid wheel set or exceeds the unpacked size limit.")

    archive = work / f"{target}.zip"
    with ZipFile(archive, "w") as bundle:
        for name, path in sorted(files.items()):
            member = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            bundle.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=6)
    packed = archive.stat().st_size
    if packed > ZIP_LIMIT:
        raise RuntimeError(f"{target} exceeds the direct-upload size limit. Revisit package contents.")
    shutil.copyfile(archive, BUILD / archive.name)
    print(f"{archive.name}: {packed:,} compressed bytes, {size:,} unpacked, {elf_count} ELF libraries")


if __name__ == "__main__":
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD, prefix="package-") as folder:
        for target, packages in PACKAGES.items():
            build(target, packages, Path(folder))
