"""Vstup skrytého konzolového pomocníka; GUI nikdy nepoužívá vlastní EXE jako Python."""
import json
import subprocess
import sys

def spust_pomocnika():
    if sys.argv[1:2] == ['--hlidac']:
        # Stejná vstupní závora jako ve zdrojové verzi: nejprve Windows Job Object.
        sys.stdin.buffer.read(1)
        return subprocess.call(json.loads(sys.argv[2]), stdin=subprocess.DEVNULL,
                               creationflags=subprocess.CREATE_NO_WINDOW)
    if sys.argv[1:2] == ['--yt-dlp']:
        import yt_dlp
        yt_dlp.main(sys.argv[2:])
        return 0
    if sys.argv[1:2] == ['--overit-balicek']:
        from overeni_balicku import over_balicek
        return over_balicek()
    return None
