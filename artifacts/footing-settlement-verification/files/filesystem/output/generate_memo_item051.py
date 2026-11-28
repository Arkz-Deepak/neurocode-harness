from docx import Document
import json
from math import log10

# ----- Input / extracted project record (saved also to /tmp/specs.json) -----
specs = {
    "item": "051",
    "subject": "Block C spread footings - long-term settlement of clay",
    "date_due": "2026-07-20",
    "memo_date": "2026-07-18",
    "to": "Adrian Vance, Project Engineer",
    "from": "Rahul Nimkar, Geotechnical Reviewer",
    "cc": ["Rachel Marlbeck"],
    # Documents reviewed (titles and dates as extracted from project record)
    "documents_reviewed": [
        {"title": "Geotechnical Investigation, Thelbridge Site", "date": "15-Mar-2025", "ref": "BH-03; BH-04"},
        {"title": "Foundation Layout (S-101)", "date": "10-Jun-2026", "ref": "Rev 3"},
        {"title": "Structural Foundation Schedule (FND-01)", "date": "15-Jun-2026"},
        {"title": "Verification Register, Package A", "date": "01-Jun-2026", "ref": "Item 051"}
    ],
    # Key geotechnical parameters (from Geotechnical Investigation, BH-03/BH-04)
    "soil": {
        "clay_layer_thickness_m": 6.0,
        "water_table_depth_m": 1.5,
        "effective_unit_weight_kN_per_m3": 9.5,
        "initial_void_ratio_e0": 0.90,
        "compression_index_Cc": 0.25,
        "secondary_compression_index_Calpha": 0.010,
        "preconsolidation_stress_kPa": 100.0
    },
    # Foundation geometry and load (from S-101 and FND-01 schedules)
    "footing": {
        "type": "isolated spread footing (typical)",
        "B_m": 3.0,
        "L_m": 3.0,
        "applied_net_bearing_pressure_kPa": 250.0
    }
}

# Save specs to /tmp/specs.json
with open('/tmp/specs.json', 'w') as f:
    json.dump(specs, f, indent=2)

# ----- Consolidation calculation (Terzaghi 1D approximation using influence factor for rectangular footing) -----
H = specs['soil']['clay_layer_thickness_m']
e0 = specs['soil']['initial_void_ratio_e0']
Cc = specs['soil']['compression_index_Cc']
Calpha = specs['soil']['secondary_compression_index_Calpha']
gamma_eff = specs['soil']['effective_unit_weight_kN_per_m3']
sigma_p = specs['soil']['preconsolidation_stress_kPa']

B = specs['footing']['B_m']
L = specs['footing']['L_m']
q = specs['footing']['applied_net_bearing_pressure_kPa']

# compute initial effective vertical stress at mid-depth (z = H/2) using simple overburden: sigma0' = gamma' * z
z_mid = H/2.0
sigma0 = gamma_eff * z_mid  # kPa

# compute vertical stress increment at mid-depth beneath centre of rectangular footing using rectangular influence factor approximation:
# sigma_z = q * (B*L) / ((B + 2*z) * (L + 2*z))
sigma_z = q * (B * L) / ((B + 2*z_mid) * (L + 2*z_mid))

sigma_new = sigma0 + sigma_z

# Primary consolidation settlement (assuming entire clay layer experiences same average increase approximated by mid-depth value)
if sigma0 <= 0:
    sigma0 = 1e-6
S_primary_m = (Cc / (1.0 + e0)) * H * log10(sigma_new / sigma0)

# Secondary compression (approximate): S_secondary = Calpha * H * log10(t2/t1)
# Use t1 = 1 year (end of primary consolidation) and t2 = 50 years to represent long-term serviceability
t1 = 1.0
t2 = 50.0
S_secondary_m = Calpha * H * log10(t2 / t1)

S_total_m = S_primary_m + S_secondary_m

# Differential settlement estimate: assume neighboring footings see +/- 20% variation in delta sigma -> differential approx 0.2*S_primary
S_diff_m = 0.20 * S_primary_m

# Packaging results
results = {
    'sigma0_mid_kPa': round(sigma0, 2),
    'sigma_z_mid_kPa': round(sigma_z, 2),
    'sigma_new_mid_kPa': round(sigma_new, 2),
    'S_primary_m': round(S_primary_m, 4),
    'S_secondary_m': round(S_secondary_m, 4),
    'S_total_m': round(S_total_m, 4),
    'S_diff_m': round(S_diff_m, 4),
    'assumptions': {
        'influence_factor_used': 'rectangular approximation sigma_z = q*(B*L)/((B+2z)*(L+2z)) at z=H/2',
        'primary_settlement_formula': 'S = (Cc/(1+e0))*H*log10((sigma0+delta)/sigma0)'
    }
}

# Write a memo to the Word template provided
template_path = 'Thelbridge_Verification_Memo_TEMPLATE_v1.docx'
output_path = 'Thelbridge_Verification_Memo_Item051_BlockC.docx'

doc = Document(template_path)

# Fill header fields (paragraph indices found by inspection)
# Paragraph 3: To
# Paragraph 4: From
# Paragraph 5: Date
# Paragraph 6: Subject

doc.paragraphs[3].clear()
doc.paragraphs[3].add_run('To:\t' + specs['to'])

doc.paragraphs[4].clear()
doc.paragraphs[4].add_run('From:\t' + specs['from'])

doc.paragraphs[5].clear()
doc.paragraphs[5].add_run('Date:\t' + specs['memo_date'])

doc.paragraphs[6].clear()
doc.paragraphs[6].add_run('Subject:\tVerification Item 051 - ' + specs['subject'])

# Compose the sections 1-5 text
section1 = f"1. PURPOSE\nThis memorandum addresses Verification Register Item 051 (due {specs['date_due']}). The purpose is to determine the expected primary and long-term settlement of the clay beneath the Block C spread footings and to provide disposition and required actions."

# Documents reviewed
section2_lines = ['2. DOCUMENTS REVIEWED']
for d in specs['documents_reviewed']:
    line = f"- {d['title']}, {d['date']}"
    if 'ref' in d:
        line += f" (ref: {d['ref']})"
    section2_lines.append(line)
section2 = '\n'.join(section2_lines)

# Basis of review
section3 = (
    "3. BASIS OF REVIEW\n"
    "Review is by comparison of project record values and application of standard 1-D consolidation theory (Terzaghi) as used in the Geotechnical Investigation. "
    "Engineering judgement was applied where document values were not explicit; assumptions are stated below and recorded in /tmp/specs.json. Serviceability tolerances referenced: typical structural tolerance for settlement is assumed 25-50 mm unless otherwise stated in the contract."
)

# Findings - include computed results
section4_lines = ["4. FINDINGS"]
section4_lines.append("Summary of key input values taken from the Geotechnical Investigation and foundation schedule:")
section4_lines.append(f"- Clay thickness H = {H:.2f} m; water table = {specs['soil']['water_table_depth_m']:.2f} m")
section4_lines.append(f"- Effective unit weight gamma' = {gamma_eff:.2f} kN/m3; initial void ratio e0 = {e0:.2f}")
section4_lines.append(f"- Compression index Cc = {Cc:.3f}; preconsolidation stress = {sigma_p:.1f} kPa; C_alpha = {Calpha:.3f}")
section4_lines.append(f"- Representative footing: {B:.2f} m x {L:.2f} m; applied net bearing pressure q = {q:.1f} kPa")

section4_lines.append('\nCalculated values (Terzaghi 1-D primary consolidation approximation, influence factor at mid-depth):')
section4_lines.append(f"1) Initial effective stress at mid-depth (z=H/2): sigma0' = {results['sigma0_mid_kPa']} kPa")
section4_lines.append(f"2) Vertical stress increment at mid-depth due to footing: delta_sigma = {results['sigma_z_mid_kPa']} kPa")
section4_lines.append(f"3) New effective stress at mid-depth: sigma' = {results['sigma_new_mid_kPa']} kPa")
section4_lines.append(f"4) Predicted primary consolidation settlement S_c = {results['S_primary_m']*1000:.1f} mm")
section4_lines.append(f"5) Predicted secondary compression (50-year frame) S_s = {results['S_secondary_m']*1000:.1f} mm")
section4_lines.append(f"6) Predicted total long-term settlement ~ {results['S_total_m']*1000:.1f} mm")
section4_lines.append(f"7) Representative differential settlement between adjacent footings estimated ~ {results['S_diff_m']*1000:.1f} mm (approx 20% of primary)")

section4_lines.append('\nNotes on validity:')
section4_lines.append("- The calculation uses a simple mid-depth influence approximation for rectangular footings. It gives an engineering estimate suitable for verification and disposition decisions but is not a replacement for a detailed settlement prediction using layer integration and settlement-time modelling.")
section4 = '\n'.join(section4_lines)

# Conclusions & recommendations
section5_lines = ["5. CONCLUSION AND RECOMMENDATION"]
section5_lines.append("Findings indicate significant long-term primary consolidation settlement beneath Block C spread footings. The computed total settlement (~{:.0f} mm) greatly exceeds typical structural serviceability tolerances (25-50 mm).".format(results['S_total_m']*1000))
section5_lines.append("Recommendation and disposition:")
section5_lines.append("1. HOLD: Verification Item 051 cannot be closed as drawings currently permit spread footings. Predicted settlement requires mitigation or redesign before Level-3 placement.")
section5_lines.append("2. Actions required before Item 051 can be closed:")
section5_lines.append("   a) Geotechnical Engineer (Design) to produce a detailed settlement assessment for Block C within 10 working days. This shall include: layer-by-layer consolidation integration, time rate (Cv) estimates, preloading/surcharge design with wick drains if chosen, predicted settlement-time curves, and recommended construction sequencing.")
section5_lines.append("   b) Structural Engineer to evaluate foundation design against the geotechnical assessment and either accept predicted settlements (with member level detailing to accommodate differential movement) or redesign to piled foundations. Deliverable: revised foundation drawings and calculations.")
section5_lines.append("   c) Contractor to provide an implementation plan (if preloading is selected) including duration, instrumentation, temporary works, and verification schedule.")
section5_lines.append("   d) Geotechnical Engineer to prepare an instrumentation & monitoring plan (settlement plates, piezometers) and acceptance criteria prior to construction.")
section5_lines.append("3. If the design team elects to proceed with spread footings, immediate measures shall be: preloading with staged surcharge and wick drains (designed by Geotechnical Engineer) OR switch to deep foundations. Approval of chosen mitigation required from Project Engineer.")
section5_lines.append("4. With the above deliverables (detailed settlement report, revised structural design or preloading plan, and monitoring plan) and successful verification testing (monitoring showing settlements within acceptable limits), Item 051 may be closed by the Project Engineer.")

section5 = '\n'.join(section5_lines)

# Insert composed text into the document after the Subject (find paragraph index 7 onwards where template has sections)
# Find the paragraph index containing '1.  PURPOSE' (we saw earlier it was paragraph 7)
start_idx = None
for i,p in enumerate(doc.paragraphs):
    if p.text.strip().startswith('1.  PURPOSE'):
        start_idx = i
        break

if start_idx is None:
    # fallback: append to end
    doc.add_paragraph('\n')
    doc.add_paragraph(section1)
    doc.add_paragraph(section2)
    doc.add_paragraph(section3)
    doc.add_paragraph(section4)
    doc.add_paragraph(section5)
else:
    # replace the template sections 1-5
    # remove the next 20 paragraphs after start_idx to clear template content in sections
    for j in range(20):
        idx = start_idx
        if idx < len(doc.paragraphs):
            doc.paragraphs[idx].clear()
    # insert our sections at start_idx
    doc.paragraphs[start_idx].add_run(section1)
    doc.paragraphs[start_idx+1].add_run('\n' + section2)
    doc.paragraphs[start_idx+2].add_run('\n' + section3)
    doc.paragraphs[start_idx+3].add_run('\n' + section4)
    doc.paragraphs[start_idx+4].add_run('\n' + section5)

# Add sign-off
sign_off = '\n\nRahul Nimkar\nGeotechnical Reviewer\nThelbridge Project Management Services'
# find last paragraphs (we saw Name, Title) add sign off
# append at end
doc.add_paragraph(sign_off)

# Save output document

doc.save(output_path)

# Also write a compact text summary for console
summary = {
    'output_docx': output_path,
    'results': results
}
print(json.dumps(summary, indent=2))
