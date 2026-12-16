"""Old definitions stay runnable after a draft edit, a new publication and archival."""

from lab import C, save, out, archive
from matrix import same
import json, gzip

ui = json.loads((out / "assembly.json").read_text())["runs"]
r = ui["controlled"]
old = json.loads(gzip.decompress((out / "raw" / (r + ".json.gz")).read_bytes()))
m = json.loads(old["definition"]["identified_channel"]["manifest_utf8"])
u = "/channel-assets/" + m["asset_id"] + "/" + str(m["version"])
refs = C.checked(C.api.get(u + "/references"))
assert r in refs["runs"] and refs["drafts"], refs
assert C.api.delete(u).status_code == 405
url = (
    "/authoring/drafts/experiment/"
    + json.loads((out / "drafts.json").read_text())["controlled"]
)
draft = C.checked(C.api.get(url))
p = draft["payload"]
p["deterministic_seed"] = "555"
C.checked(
    C.api.put(
        url,
        headers={"If-Match": str(draft["revision"])},
        json=dict(kind="experiment", name=draft["name"], payload=p),
    )
)
new = C.post(
    "/channel-assets/publish",
    job_id=m["job_id"],
    name=m["name"],
    report_sha256=m["approval"]["report_sha256"],
    capability=m["usage"]["capability"],
)
assert new["id"] == m["asset_id"] and new["version"] > m["version"]
assert C.post(u + "/archive")["archived"]
assert C.api.post(
    "/authoring/experiments/" + draft["draft_id"] + "/runs"
).status_code in [400, 409, 422]
rep = archive(C.post("/runs/" + r + "/rerun")["run_id"])
same(old, rep)
save(
    "history.json",
    dict(
        run=r,
        repeat=rep["history"]["command"]["run_id"],
        equal_events=len(rep["history"]["events"]),
        references=refs,
        definition_sha256=old["history"]["command"]["authored_definition_sha256"],
        archived=m["version"],
        latest=new["version"],
        edited_seed=p["deterministic_seed"],
    ),
)
