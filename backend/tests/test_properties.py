from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZIP_DEFLATED, ZipFile, ZipInfo

from hypothesis import given, settings, strategies as st

from shared.fingerprint import fingerprint
from shared.validation import extract, validate

BASE = Path(__file__).resolve().parents[2]/"starter_kit"/"submission"
FILES = sorted(p.relative_to(BASE).as_posix() for p in BASE.rglob("*") if p.is_file())
EXPECTED = fingerprint(BASE,validate(BASE)[0])


@settings(deadline=None, max_examples=60)
@given(st.permutations(FILES),st.integers(1980,2107),st.sampled_from([ZIP_STORED,ZIP_DEFLATED]),
       st.sampled_from([b"\n",b"\r\n",b"\r"]),st.booleans(),st.integers(1,255))
def test_content_identity(order, year, compression, newline, wrapped, mask):
    with TemporaryDirectory() as td:
        archive = Path(td)/"random.zip"
        with ZipFile(archive,"w") as z:
            for name in order:
                data = (BASE/name).read_bytes()
                if not name.endswith(".bin"):
                    data = data.replace(b"\r\n",b"\n").replace(b"\n",newline)
                item = ZipInfo(("submission/" if wrapped else "")+name,(year,1,1,0,0,0))
                z.writestr(item,data,compress_type=compression)
            z.writestr(".DS_Store",b"x")
            z.writestr("__pycache__/a.pyc",b"x")
        root = Path(td)/"extracted"
        manifest,_ = extract(archive,root)
        assert fingerprint(root,manifest) == EXPECTED
        weights = root/manifest["weights"]
        data = bytearray(weights.read_bytes())
        data[0] ^= mask
        weights.write_bytes(data)
        assert fingerprint(root,manifest)["submission_uuid"] != EXPECTED["submission_uuid"]
