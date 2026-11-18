import pcbnew, sys
f = sys.argv[1]
b = pcbnew.LoadBoard(f)
gnd = b.GetNetcodeFromNetname('GND')
bb = b.GetBoardEdgesBoundingBox()
print("gnd", gnd, "bbox", pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()))
for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNetCode(gnd)
    o = z.Outline()
    o.NewOutline()
    for x, y in [(bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()), (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())]:
        o.Append(pcbnew.VECTOR2I(x, y))
    z.SetLocalClearance(pcbnew.FromMM(0.3))
    z.SetMinThickness(pcbnew.FromMM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)   # SMD pads solid (fine-pitch GND pins), THT thermal
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)   # no floating copper
    b.Add(z)
    print("zone added", layer)
filler = pcbnew.ZONE_FILLER(b)
filler.Fill(b.Zones())
b.Save(f)
print("saved", f, "tracks", len(b.GetTracks()), "zones", b.GetAreaCount())
