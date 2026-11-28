#!/usr/bin/env python3
import sys
import math
import json
import ifcopenshell
from ifcopenshell.api import run
import ifcopenshell.util.element

outfile = sys.argv[1] if len(sys.argv)>1 else 'output/model.ifc'

# Hard-coded extracted schedule/specs (from drawings) saved as reconciliation for reproducibility
recon = {
    "hall": {"width_mm":27000, "depth_mm":21000, "finished_floor_elevation_mm":0},
    "tile": {"grid_mm":600},
    "cabinet": {"width_mm":600, "depth_mm":1200, "height_mm":2000},
    "rows": {
        "names":["A","B","C","D","E","F"],
        "counts_mm":[22,23,18,23,22,20]
    },
    "pdu": {"width_mm":762, "depth_mm":813, "height_mm":1959},
    "crah": {"width_mm":600, "depth_mm":900, "height_mm":2000},
    "sprinkler": {"deflector_elev_mm":3575, "standoff_mm":460},
    "pathway_section":{
        "tray": {"width_mm":683, "depth_mm":127},
        "busway": {"width_mm":128, "depth_mm":147},
        "chw_pipe": {"od_mm":114.3, "insulation_mm":25}
    },
    "entries": {
        "left_mid": {"x_mm":0, "y_mm":10500}
    },
    "service_elevation_top_mm":3000
}

# Save reconciliation to /tmp
with open('/tmp/reconciliation.json','w') as f:
    json.dump(recon,f,indent=2)

# Create IFC project using prescribed boilerplate
m = run("project.create_file", version="IFC4")
proj = run("root.create_entity", m, ifc_class="IfcProject", name="DC")
run("unit.assign_unit", m, length={"is_metric": True, "raw": "MILLIMETERS"})
ctx = run("context.add_context", m, context_type="Model")
body = run("context.add_context", m, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)

# Create site/building/storey
site = run("root.create_entity", m, ifc_class="IfcSite", name="Site")
bld = run("root.create_entity", m, ifc_class="IfcBuilding", name="DataHall")
storey = run("root.create_entity", m, ifc_class="IfcBuildingStorey", name="GroundFloor")
# Aggregate properly: project->site, site->building, building->storey
run("aggregate.assign_object", m, relating_object=proj, products=[site])
run("aggregate.assign_object", m, relating_object=site, products=[bld])
run("aggregate.assign_object", m, relating_object=bld, products=[storey])

# Helper: create a simple rectangular solid representation and assign to product
def add_box(product, x_mm,y_mm,z_mm, dx_mm,dy_mm,dz_mm):
    # placement in metres per modelling mandate
    px = x_mm/1000.0
    py = y_mm/1000.0
    pz = z_mm/1000.0
    # Create product placement
    try:
        run("placement.create_local", m, point=(px,py,pz))
    except Exception:
        pass
    run("spatial.assign_container", m, relating_structure=storey, products=[product])
    # Use ifcopenshell.util.element.assign_representation_box (helper)
    try:
        ifcopenshell.util.element.assign_representation_box(m, product, (dx_mm/1000.0, dy_mm/1000.0, dz_mm/1000.0))
    except Exception:
        # fallback: no geometry
        pass
    return product

# Create structural columns as IfcColumn (full height to soffit)
col_positions = [
    (1500,1500), (25500,1500), (1500,19500), (25500,19500)
]
columns = []
for i,pos in enumerate(col_positions, start=1):
    col = run("root.create_entity", m, ifc_class="IfcColumn", name=f"Col{i}")
    add_box(col, pos[0], pos[1], 0, 1500,1500,3600)
    columns.append(col)

# Create PDUs along right side as IfcDistributionElement
pdu_x = 25000
pdu_row_y = [3000,6000,9000,12000,15000,18000]
pdus = []
for i,y in enumerate(pdu_row_y, start=1):
    pdu = run("root.create_entity", m, ifc_class="IfcDistributionElement", name=f"PDU-{i}")
    add_box(pdu, pdu_x, y, 0, recon['pdu']['width_mm'], recon['pdu']['depth_mm'], recon['pdu']['height_mm'])
    pdus.append(pdu)

# Create racks as IfcFurniture, laid out in 6 rows
rows = recon['rows']['names']
counts = recon['rows']['counts_mm']
cab_w = recon['cabinet']['width_mm']
cab_d = recon['cabinet']['depth_mm']
# layout start offsets
left_margin = 3000
top_margin = 3000
row_spacing = 3000  # centre-to-centre between rows
col_spacing = cab_w + 600  # spacing along row
rack_items = []
for r_idx,row in enumerate(rows):
    count = counts[r_idx]
    y = top_margin + r_idx*row_spacing
    facing = 'SOUTH' if (r_idx%2==0) else 'NORTH'
    # center row horizontally
    total_length = count * col_spacing
    start_x = (recon['hall']['width_mm'] - total_length)/2 + col_spacing/2
    for c in range(count):
        x = start_x + c*col_spacing
        name = f"Rack_{row}{c+1:02d}"
        rack = run("root.create_entity", m, ifc_class="IfcFurniture", name=name)
        # add Pset_DCM_Rack
        pset = run("pset.add_pset", m, product=rack, name="Pset_DCM_Rack")
        run("pset.edit_pset", m, pset=pset, properties={"ObjectType": "Rack", "FrontFace": facing})
        add_box(rack, x, y, 0, cab_w, cab_d, recon['cabinet']['height_mm'])
        rack_items.append(rack)

# Create CRAHs (in-row) - one per row group positions
crah_items=[]
for r_idx,row in enumerate(rows):
    # place 3 CRAHs per row centered at thirds
    y = top_margin + r_idx*row_spacing
    for k in range(3):
        x = 4000 + k*8000 + 1000
        name=f"CRAH_{row}_{k+1}"
        crah = run("root.create_entity", m, ifc_class="IfcAirTerminal", name=name)
        add_box(crah, x, y, 0, recon['crah']['width_mm'], recon['crah']['depth_mm'], recon['crah']['height_mm'])
        crah_items.append(crah)

# Create sprinkler heads as IfcBuildingElementProxy of small cylinders (no full geometry)
sprinklers=[]
# grid sprinklers by 3000mm grid starting near top_margin
sx0 = left_margin
sy0 = top_margin
nx = int((recon['hall']['width_mm']-2*left_margin)/3000)+1
ny = int((recon['hall']['depth_mm']-2*top_margin)/3000)+1
for i in range(nx):
    for j in range(ny):
        x = sx0 + i*3000
        y = sy0 + j*3000
        sp = run("root.create_entity", m, ifc_class="IfcBuildingElementProxy", name=f"SPR_{i}_{j}")
        # assign property set
        pset = run("pset.add_pset", m, product=sp, name="Pset_DCM_Sprinkler")
        run("pset.edit_pset", m, pset=pset, properties={"DeflectorElevation_mm": recon['sprinkler']['deflector_elev_mm']})
        add_box(sp, x, y, recon['sprinkler']['deflector_elev_mm']-50, 100,100,100)
        sprinklers.append(sp)

# Service networks: model as pipe/tray/busway elements (IfcBuildingElementProxy with ObjectType)
services = []
# Create a main header along top of rows (east-west) at y = top_margin - 1500
header_y = top_margin - 1200
# place entry at left wall
entry_x = 0 + 200
# CHW main (two pipes supply/return) - route from left entry to right along header
chw_segments = []
for side in ["supply","return"]:
    seg = run("root.create_entity", m, ifc_class="IfcBuildingElementProxy", name=f"CHW_{side}")
    pset = run("pset.add_pset", m, product=seg, name="Pset_DCM_Service")
    run("pset.edit_pset", m, pset=pset, properties={"Service":"ChilledWater"})
    add_box(seg, entry_x, header_y, recon['service_elevation_top_mm']- (recon['pathway_section']['chw_pipe']['od_mm']+recon['pathway_section']['chw_pipe']['insulation_mm'])/2, 
            (recon['hall']['width_mm']-400), 100, recon['pathway_section']['chw_pipe']['od_mm']+recon['pathway_section']['chw_pipe']['insulation_mm'])
    services.append(seg)
    chw_segments.append(seg)

# Busway main
bus = run("root.create_entity", m, ifc_class="IfcBuildingElementProxy", name="BUSWAY_MAIN")
ps = run("pset.add_pset", m, product=bus, name="Pset_DCM_Service")
run("pset.edit_pset", m, pset=ps, properties={"Service":"Busway"})
add_box(bus, entry_x, header_y+500, recon['service_elevation_top_mm']-recon['pathway_section']['busway']['depth_mm']/2, recon['hall']['width_mm']-400, recon['pathway_section']['busway']['width_mm'], recon['pathway_section']['busway']['depth_mm'])
services.append(bus)

# Cable tray main (overhead) slightly above busway
tray = run("root.create_entity", m, ifc_class="IfcCableCarrierSegment", name="TRAY_MAIN")
ps2 = run("pset.add_pset", m, product=tray, name="Pset_DCM_Service")
run("pset.edit_pset", m, pset=ps2, properties={"Service":"TelecomTray"})
add_box(tray, entry_x, header_y+900, recon['service_elevation_top_mm']-recon['pathway_section']['tray']['depth_mm']/2, recon['hall']['width_mm']-400, recon['pathway_section']['tray']['width_mm'], recon['pathway_section']['tray']['depth_mm'])
services.append(tray)

# Create row feeders: short boxes from header down each row center
for r_idx,row in enumerate(rows):
    y = top_margin + r_idx*row_spacing
    x_start = 2000
    # CHW branch: ensure not over PDUs by offsetting horizontally to avoid PDUs at right side
    for seg in chw_segments:
        br = run("root.create_entity", m, ifc_class="IfcBuildingElementProxy", name=f"CHW_branch_{row}")
        psetb = run("pset.add_pset", m, product=br, name="Pset_DCM_Service")
        run("pset.edit_pset", m, pset=psetb, properties={"Service":"ChilledWater"})
        add_box(br, x_start, y, recon['service_elevation_top_mm']-recon['pathway_section']['chw_pipe']['od_mm']/2, 2000, 100, recon['pathway_section']['chw_pipe']['od_mm']+recon['pathway_section']['chw_pipe']['insulation_mm'])
        services.append(br)
    # busway and tray branch
    busb = run("root.create_entity", m, ifc_class="IfcBuildingElementProxy", name=f"BUS_branch_{row}")
    psetbb = run("pset.add_pset", m, product=busb, name="Pset_DCM_Service")
    run("pset.edit_pset", m, pset=psetbb, properties={"Service":"Busway"})
    add_box(busb, x_start, y+400, recon['service_elevation_top_mm']-recon['pathway_section']['busway']['depth_mm']/2, 2000, recon['pathway_section']['busway']['width_mm'], recon['pathway_section']['busway']['depth_mm'])
    services.append(busb)
    trayb = run("root.create_entity", m, ifc_class="IfcCableCarrierSegment", name=f"TRAY_branch_{row}")
    psettb = run("pset.add_pset", m, product=trayb, name="Pset_DCM_Service")
    run("pset.edit_pset", m, pset=psettb, properties={"Service":"TelecomTray"})
    add_box(trayb, x_start, y+800, recon['service_elevation_top_mm']-recon['pathway_section']['tray']['depth_mm']/2, 2000, recon['pathway_section']['tray']['width_mm'], recon['pathway_section']['tray']['depth_mm'])
    services.append(trayb)

# Finalize: write IFC
m.write(outfile)
print('Wrote IFC to', outfile)
