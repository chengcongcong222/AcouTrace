from lab import C, setup, save

cases = {}
for label, distance in [("native", 60), ("controlled", 80)]:
    s, p = setup(label, 11, 10, distance)
    cases[label] = C.draft(
        "experiment", "浅水六节点 · " + str(distance) + " m 指定链路", p
    )
save("drafts.json", cases)
