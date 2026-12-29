"""시험용 인증서. 백신이 제 인증서로 https를 다시 싸는 것을 흉내 냄. test_certs.py와 packaging/check_certs.py가 씀."""
import os
import secrets
import shutil
import subprocess
from pathlib import Path

CNF = """[req]
distinguished_name=dn
prompt=no
x509_extensions=none
[none]
[dn]
CN=karly-shield-{1}
[loose]
basicConstraints=CA:TRUE
[neat]
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
[loose_site]
subjectAltName={0}
extendedKeyUsage=serverAuth
[neat_site]
subjectAltName={0}
extendedKeyUsage=serverAuth
authorityKeyIdentifier=keyid
[ca]
default_ca=one
[one]
database=db.txt
new_certs_dir=.
serial=serial
default_md=sha256
policy=any
copy_extensions=none
unique_subject=no
[any]
commonName=supplied
"""


def make(d: Path, kind: str, hosts, old: bool = False) -> tuple[Path, Path, Path]:
    """(믿을 것, 사이트 것, 열쇠). loose: 적는 방법이 옛것(critical 표시도 키 번호도 없음), neat: 요즘 것. old면 사이트 것의 날짜가 지났음."""
    d.mkdir(parents=True)
    git = Path(r"C:\Program Files\Git\usr\bin\openssl.exe")
    exe = os.getenv("OPENSSL") or (str(git) if git.exists() else shutil.which("openssl"))
    (d / "c.cnf").write_text(CNF.format(",".join(f"DNS:{h}" for h in hosts), secrets.token_hex(4)))      # 이름이 같은 루트가 여럿이면 엉뚱한 것과 견줌
    (d / "db.txt").write_text("")
    (d / "serial").write_text("1000")

    def run(*a):
        r = subprocess.run([exe, *a], cwd=d, capture_output=True, text=True)
        assert not r.returncode, r.stderr
    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-config", "c.cnf", "-extensions", kind, "-keyout", "cakey.pem", "-out", "ca.pem")
    run("req", "-newkey", "rsa:2048", "-nodes", "-config", "c.cnf", "-keyout", "key.pem", "-out", "leaf.csr", "-subj", f"/CN={hosts[0]}")
    run("ca", "-batch", "-config", "c.cnf", "-cert", "ca.pem", "-keyfile", "cakey.pem", "-extensions", f"{kind}_site", "-in", "leaf.csr", "-out", "leaf.pem", "-notext",
        *(("-startdate", "20200101000000Z", "-enddate", "20210101000000Z") if old else ("-startdate", "20200101000000Z", "-days", "2")))
    return d / "ca.pem", d / "leaf.pem", d / "key.pem"
