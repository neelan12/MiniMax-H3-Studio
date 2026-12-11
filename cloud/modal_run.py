# Runs the Modal command-line tool with Windows' certificate store (truststore), so it also works while an antivirus
# scans HTTPS. usage: python modal_run.py <any modal args>   e.g.  python modal_run.py app list
import sys
try:
    import truststore; truststore.inject_into_ssl()
except Exception:
    pass
from modal.__main__ import main
sys.argv = ["modal"] + sys.argv[1:]
main()
