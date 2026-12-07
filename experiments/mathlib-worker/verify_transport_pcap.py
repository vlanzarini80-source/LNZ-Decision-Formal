import json, pathlib, os, subprocess
p=pathlib.Path(os.environ["RUNNER_TEMP"])/"lnz-evidence"
t=json.loads((p/"transport-tuple.json").read_text())
s=subprocess.check_output(["sudo","tcpdump","-nn","-tt","-r",str(p/"transport.pcap")],text=True)
(p/"pcap-decoded.txt").write_text(s)
src=str(t["local"][0])+"."+str(t["local"][1])
dst=str(t["remote"][0])+"."+str(t["remote"][1])
rst=[x for x in s.splitlines() if src+" > "+dst+":" in x and ("Flags [R]" in x or "Flags [R.]" in x)]
assert rst, "No outbound reset in captured flow"
(p/"pcap-audit.json").write_text(json.dumps({"outboundReset":rst,"tuple":t}))
