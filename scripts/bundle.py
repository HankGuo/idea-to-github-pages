"""Package an explicitly reviewed public tree as a reproducible local ZIP. Never upload."""
import argparse
import io
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

if __package__:
    from .packet import read_manifest, sha
else:
    from packet import read_manifest, sha


def inventory(root, expected):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("缺少原始预览目录或目录为链接。")
    pending = [root]
    allowed_dirs = {p for name in expected for p in (root / name).parents}
    found = {}
    while pending:
        for file in pending.pop().iterdir():
            if file.is_symlink():
                raise ValueError("预览目录内存在链接，请重新预检。")
            if file.is_dir() and file in allowed_dirs:
                pending.append(file)
                continue
            name = file.relative_to(root).as_posix()
            if not file.is_file() or name not in expected or file.stat().st_size != expected[name]["size"]:
                raise ValueError("预览文件已变化，请重新预检。")
            data = file.read_bytes()
            if sha(data) != expected[name]["sha256"]:
                raise ValueError("预览内容与核对时不同，请重新预检。")
            found[name] = data
    if found.keys() != expected.keys():
        raise ValueError("缺少已核对的文件，请重新预检。")
    return found


def bundle(review, expect, out):
    if (review.is_symlink() or (review/"preview").is_symlink() or out.suffix.lower() != ".zip"
            or out.resolve().is_relative_to(review.resolve())):
        raise ValueError("选择原始预检目录，导出到目录外的新 .zip 文件。")
    manifest = read_manifest(review/"manifest.json")
    if expect != manifest["fingerprint"]:
        raise ValueError("版本不符。请先打开 review.html 核对本次指纹。")
    files = inventory(review/"preview"/manifest["project"], {f["path"]:f for f in manifest["files"]})
    buffer = io.BytesIO()
    with ZipFile(buffer,"w") as archive:
        for name in sorted(files):
            info = ZipInfo(name, date_time=(1980,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name])
    payload = buffer.getvalue()
    with out.open("xb") as dest:
        dest.write(payload)
    return {"files":len(files), "fingerprint":expect, "zip_sha256":sha(payload), "uploaded":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path, help="Directory containing review.html and manifest.json")
    parser.add_argument("--expect", required=True, help="Full fingerprint of the reviewed tree")
    parser.add_argument("--out", type=Path, required=True, help="A new .zip outside the review directory")
    args = parser.parse_args()
    try:
        result = bundle(args.review, args.expect, args.out)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
