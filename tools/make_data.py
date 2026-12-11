#!/usr/bin/env python3
"""Builds data/*.json and data/seed.js (the file:// friendly bundle) from the definitions below.

Everything the product 'knows' before the agent runs lives here:
  CATALOGUE  - the ESG requirement catalogue (what a buyer expects a supplier chain to disclose)
  COMPANIES  - registry of buyer + suppliers with an official-document directory
  SEED       - evidence read during research. These rows are labelled 'research-seed' and are
               superseded by agent-verified rows (verbatim quote + page checked) once the agent runs.
  BUYER      - Ashok Leyland profile (from the earlier knowledge base + AL's own supplier documents)
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(HERE, '..', 'data')

def E(**k): return k  # tiny helper for enum maps

# ----------------------------------------------------------------------------------------------
# 1. Requirement catalogue. 'req.kind': source = stated in AL's own documents,
#    derived = derived from an AL target, assumed = scoring band chosen by us (editable).
# ----------------------------------------------------------------------------------------------
TIERS = {
  1: {'name': 'Tier 1 - the tyre maker', 'short': 'Tier 1', 'blurb': "The supplier's own plants and management systems (what AL contracts with)."},
  2: {'name': 'Tier 2 - the tyre maker\'s suppliers', 'short': 'Tier 2', 'blurb': 'Natural-rubber processors and dealers, synthetic rubber, carbon black, steel cord / bead wire, fabric, chemicals.'},
  3: {'name': 'Tier 3 - origin', 'short': 'Tier 3', 'blurb': 'Rubber smallholders and plantations, petrochemical and coal-tar feedstock, iron ore and steel mills.'},
}
ENUM = {
 't1_sbt': {'validated': (100, 'SBTi-validated target'), 'committed': (60, 'Committed to SBTi, not validated'), 'own_nz': (40, 'Own net-zero / neutrality target, no SBTi'), 'none': (0, 'No target found')},
 't1_s3': {'by_category': (100, 'Scope 3 reported by category'), 'total_only': (60, 'Scope 3 total only'), 'none': (0, 'Scope 3 not reported')},
 't1_assur': {'reasonable_core': (100, 'Reasonable assurance on BRSR Core'), 'reasonable': (90, 'Reasonable assurance (other scope)'), 'limited': (60, 'Limited assurance'), 'unstated': (40, 'Assurer named, level not stated'), 'none': (0, 'No external assurance')},
 't2_map': {'all_materials': (100, 'All major materials mapped'), 'multi': (75, 'Several materials mapped'), 'nr_only': (50, 'Natural rubber only'), 'tier1_only': (20, 'Tier 1 suppliers only'), 'none': (0, 'No mapping disclosed')},
 't2_s3c1': {'reported': (100, 'Purchased goods (Cat 1) reported'), 'total_only': (40, 'Only total Scope 3'), 'none': (0, 'Not reported')},
 't2_dec': {'target': (100, 'Supplier emissions target with coverage'), 'programme': (60, 'Supplier decarbonisation programme'), 'planned': (30, 'Planned / piloting'), 'none': (0, 'None found')},
 't3_trace': {'plot': (100, 'Plot / farm geolocated'), 'farm': (85, 'Traced to farm / smallholder group'), 'mill': (60, 'Traced to processing mill'), 'country': (20, 'Country of origin only'), 'none': (0, 'No traceability disclosed')},
 't3_eudr': {'dd_system': (100, 'EUDR due-diligence system in place'), 'working': (60, 'Building traceability for EUDR'), 'commit': (40, 'Deforestation-free policy only'), 'none': (0, 'Nothing found')},
 't3_gpsnr': {'member': (100, 'GPSNR member, policy implemented'), 'aligned': (70, 'Policy aligned to GPSNR'), 'own': (40, 'Own natural-rubber policy'), 'none': (0, 'No NR policy found')},
 't3_smallholder': {'programme_q': (100, 'Quantified smallholder / community programme'), 'programme': (60, 'Programme or inclusive sourcing described'), 'none': (0, 'None found')},
 't3_feedstock': {'disclosed': (100, 'Origin of SR / carbon-black / steel feedstock disclosed'), 'partial': (50, 'Partial'), 'none': (0, 'Not disclosed')},
}
def enum(i): return {k: {'s': v[0], 'l': v[1]} for k, v in ENUM[i].items()}

def I(id, tier, group, label, kind, unit='', better='higher', w=0, scored=True, scale=None, find='', where='', req=None, materials=None, derive=None, step=None):
    d = {'id': id, 'tier': tier, 'group': group, 'label': label, 'kind': kind, 'unit': unit, 'better': better, 'w': w, 'scored': scored, 'find': find, 'where': where}
    if scale: d['scale'] = {'best': scale[0], 'worst': scale[1]}
    if id in ENUM: d['enum'] = enum(id)
    if req: d['req'] = {'kind': req[0], 'basis': req[1], 'text': req[2]}
    if materials: d['materials'] = materials
    if derive: d['derive'] = derive
    return d

CAT = []
# ---- Tier 1
CAT += [
 I('t1_s12', 1, 'Climate', 'Scope 1 + 2 emissions', 'num', 'tCO2e', 'lower', scored=False, find='scope 1 scope 2 GHG emissions total tCO2e market-based', where='BRSR Principle 6 (Essential 7); sustainability report GHG table'),
 I('t1_turn', 1, 'Climate', 'Revenue from operations', 'num', 'Rs crore', 'higher', scored=False, find='revenue from operations turnover Rs crore', where='BRSR Section A (Q.21); annual report'),
 I('t1_int', 1, 'Climate', 'GHG intensity (Scope 1+2 per Rs crore)', 'num', 'tCO2e/Rs cr', 'lower', 10, scale=(20, 60), find='GHG emission intensity per rupee of turnover', where='BRSR Principle 6 (Essential 7); BRSR Core attribute 1',
   req=('assumed', 'Scoring band', 'Band 20-60 tCO2e/Rs crore is our assumption for tyre makers (only one peer value found). Replace with a sector benchmark.'), derive={'num': 't1_s12', 'den': 't1_turn'}),
 I('t1_re', 1, 'Climate', 'Renewable share of energy', 'pct', '%', 'higher', 20, scale=(60, 0), find='renewable energy share of total energy consumption percentage', where='BRSR Principle 6 (Essential 1); energy table',
   req=('derived', 'AL RE100 by 2030; Supplier CoC s2', "AL expects suppliers to 'increase renewable energy use' (CoC s2) and runs RE100 by 2030 itself. We score 60% as full marks."), derive={'num': 't1_energy_re', 'den': 't1_energy', 'mult': 100}),
 I('t1_sbt', 1, 'Climate', 'Science-based / net-zero target', 'enum', '', 'cat', 20, find='SBTi science based targets validated net zero target year', where='Sustainability report - climate strategy; CDP C4.1/C4.2',
   req=('source', 'Supplier CoC s2', "Suppliers must 'set science-based, time-bound emission reduction ... goals aligned with the Paris Agreement'.")),
 I('t1_s3', 1, 'Climate', 'Scope 3 reporting depth', 'enum', '', 'cat', 10, find='Scope 3 emissions categories purchased goods and services total tCO2e', where='BRSR Principle 6 leadership indicators; CDP C6.5',
   req=('derived', 'AL Scope 3 Cat 1 accounting', "AL cannot compute purchased-goods emissions credibly without supplier Scope 3 / product footprints.")),
 I('t1_energy', 1, 'Climate', 'Total energy consumption', 'num', 'GJ', 'lower', scored=False, find='total energy consumed GJ', where='BRSR Principle 6 (Essential 1)'),
 I('t1_energy_re', 1, 'Climate', 'Renewable energy consumed', 'num', 'GJ', 'higher', scored=False, find='energy from renewable sources total GJ', where='BRSR Principle 6 (Essential 1)'),
 I('t1_water', 1, 'Water', 'Water withdrawal', 'num', 'kL', 'lower', scored=False, find='total volume of water withdrawal kilolitres', where='BRSR Principle 6 (Essential 3)'),
 I('t1_waste', 1, 'Waste', 'Total waste generated', 'num', 'MT', 'lower', scored=False, find='total waste generated metric tonnes', where='BRSR Principle 6 (Essential 9)'),
 I('t1_landfill_mt', 1, 'Waste', 'Waste sent to landfill', 'num', 'MT', 'lower', scored=False, find='waste disposed landfilling metric tonnes', where='BRSR Principle 6 (Essential 9)'),
 I('t1_landfill', 1, 'Waste', 'Landfill share of waste', 'pct', '%', 'lower', 8, scale=(0, 20), find='landfilling share of total waste', where='Derived from landfill / total waste',
   req=('derived', 'AL zero-waste-to-landfill target; CoC s2', "AL targets zero waste to landfill and asks suppliers to 'reduce waste, favour closed-loop systems'."), derive={'num': 't1_landfill_mt', 'den': 't1_waste', 'mult': 100}),
 I('t1_ltifr', 1, 'Safety', 'Lost-time injury frequency (workers)', 'num', 'per mn hrs', 'lower', 10, scale=(0, 1.0), find='lost time injury frequency rate LTIFR workers per million person hours', where='BRSR Principle 3 (Essential 11); BRSR Core attribute 5',
   req=('source', 'Supplier CoC s4', "Suppliers must 'target zero fatal and non-fatal occupational injuries'.")),
 I('t1_assur', 1, 'Governance', 'External assurance of ESG data', 'enum', '', 'cat', 10, find='assurance reasonable limited BRSR Core independent assurance statement', where='BRSR Section A / assurance statement',
   req=('derived', 'SEBI BRSR Core', 'BRSR Core requires reasonable assurance for the top listed companies; AL itself uses reasonable assurance (DNV).')),
 I('t1_rating', 1, 'Governance', 'Best third-party ESG score (0-100)', 'num', '/100', 'higher', 12, scale=(80, 40), find='EcoVadis score medal S&P Global CSA score ESG rating', where='Sustainability report - ESG ratings page',
   req=('assumed', 'Scoring band', 'EcoVadis / S&P CSA scores are used as-is; 80 = full marks, 40 = zero (our band).')),
 I('t1_women', 1, 'Social', 'Women in workforce', 'pct', '%', 'higher', scored=False, find='women employees percentage of total employees', where='BRSR Principle 3 (Essential 1)'),
]
# ---- Tier 2
CAT += [
 I('t2_code', 2, 'Supplier management', 'Upstream suppliers signed supplier policy / code', 'pct', '%', 'higher', 15, scale=(100, 0), find='percentage of suppliers signed sustainable procurement policy supplier code of conduct', where='Sustainability report - supply chain; BRSR Principle 5/2',
   req=('source', 'Supplier CoC s5', "Suppliers are 'encouraged to cascade the Code and due diligence to their own suppliers'.")),
 I('t2_assess', 2, 'Supplier management', 'Procurement value covered by supplier ESG assessment / audit', 'pct', '%', 'higher', 25, scale=(100, 0), find='percentage of procurement value suppliers assessed audited ESG environmental social', where='BRSR Principle 2/5 value-chain assessment; CDP C12.1',
   req=('source', 'AL Supplier ESG Process, step 3 and target', "AL's own target: '100% significant suppliers assessed on ESG focus areas by 2025'. Same expectation, one tier down.")),
 I('t2_assess_n', 2, 'Supplier management', 'Number of suppliers ESG-assessed', 'num', 'suppliers', 'higher', scored=False, find='number of suppliers assessed EcoVadis audits', where='Sustainability report - supply chain'),
 I('t2_map', 2, 'Supplier management', 'Depth of supplier mapping', 'enum', '', 'cat', 10, find='supply chain mapped tier suppliers mapped raw materials', where='CDP C1.24 (supplier tiers mapped); sustainability report',
   req=('source', 'Supplier CoC s5', "'On request, map the supply chain back to origin.'")),
 I('t2_nrpol', 2, 'Natural rubber', 'Natural-rubber suppliers signed NR policy', 'pct', '%', 'higher', 10, scale=(100, 0), find='natural rubber suppliers signed sustainable natural rubber policy percentage', where='Natural rubber policy; sustainability report',
   req=('source', 'Supplier CoC s2', "'Avoid illegal deforestation and protect key biodiversity areas.'"), materials=['NR']),
 I('t2_iso', 2, 'Supplier management', 'Inputs (by value) from ISO 14001-certified vendors', 'pct', '%', 'higher', 10, scale=(100, 0), find='percentage of inputs sourced from vendors ISO 14001 certified', where='BRSR Principle 2 (Q.3)',
   req=('source', 'Supplier CoC s2', "Suppliers must 'operate an environmental management system'.")),
 I('t2_sust', 2, 'Materials', 'Sustainable (recycled / renewable) material in tyres', 'pct', '%', 'higher', 15, scale=(40, 0), find='sustainable materials percentage recycled renewable raw material tyres', where='Sustainability report - materials; CDP C3',
   req=('derived', 'Sector target', 'Apollo and CEAT both publish a 40% sustainable-material target for 2030; 40% is used as full marks.')),
 I('t2_s3c1', 2, 'Climate', 'Purchased-goods (Cat 1) emissions disclosure', 'enum', '', 'cat', 10, find='Scope 3 category 1 purchased goods and services emissions tCO2e', where='CDP C6.5; sustainability report GHG inventory',
   req=('derived', 'AL Scope 3 Cat 1', "Needed so AL's own Cat 1 can use supplier-specific data instead of averages.")),
 I('t2_dec', 2, 'Climate', 'Supplier decarbonisation programme', 'enum', '', 'cat', 10, find='supplier engagement decarbonisation programme suppliers emissions target', where='CDP C12.1; sustainability report',
   req=('source', 'Supplier CoC s2', 'Same science-based expectation passed one tier down.')),
 I('t2_mat', 2, 'Materials', 'Raw materials with supplier-chain disclosure (of 5)', 'num', 'count', 'higher', 10, scale=(5, 0), find='', where='Derived from the five t2_src_* flags',
   req=('derived', 'AL Supplier CoC s5', 'Tyre footprint sits mostly in natural rubber, synthetic rubber, carbon black, steel and fabric. Disclosure on each is expected.'), derive={'count': ['t2_src_nr', 't2_src_sr', 't2_src_cb', 't2_src_steel', 't2_src_fabric']}),
 I('t2_src_nr', 2, 'Materials', 'Natural rubber supply chain disclosed', 'bool', '', 'higher', scored=False, find='natural rubber suppliers dealers processors sourcing', where='Natural rubber policy; sustainability report', materials=['NR']),
 I('t2_src_sr', 2, 'Materials', 'Synthetic rubber supply chain disclosed', 'bool', '', 'higher', scored=False, find='synthetic rubber suppliers sourcing styrene butadiene', where='Sustainability report; CDP', materials=['SR']),
 I('t2_src_cb', 2, 'Materials', 'Carbon black supply chain disclosed', 'bool', '', 'higher', scored=False, find='carbon black suppliers sourcing recovered carbon black', where='Sustainability report; CDP', materials=['CB']),
 I('t2_src_steel', 2, 'Materials', 'Steel cord / bead wire supply chain disclosed', 'bool', '', 'higher', scored=False, find='steel cord bead wire suppliers sourcing', where='Sustainability report; CDP', materials=['STEEL']),
 I('t2_src_fabric', 2, 'Materials', 'Fabric / textile cord supply chain disclosed', 'bool', '', 'higher', scored=False, find='nylon polyester fabric textile cord suppliers sourcing', where='Sustainability report; CDP', materials=['FABRIC']),
 I('t2_loc', 2, 'Supplier management', 'Local sourcing share', 'pct', '%', 'higher', scored=False, find='percentage sourced from local suppliers within India', where='BRSR Principle 2 / 8'),
 I('t2_msme', 2, 'Supplier management', 'Inputs from MSME / small producers', 'pct', '%', 'higher', scored=False, find='input material sourced from MSMEs small producers percentage', where='BRSR Principle 2 (Essential 4); BRSR Core attribute 7'),
]
# ---- Tier 3
CAT += [
 I('t3_trace', 3, 'Natural rubber', 'Natural-rubber traceability depth', 'enum', '', 'cat', 30, find='natural rubber traceability farm plot geolocation processing facility mill percentage of volume traced', where='Natural rubber policy; sustainability report; CDP C1.24 / C2.x',
   req=('source', 'Supplier CoC s2 and s5', "'Avoid illegal deforestation' and 'map the supply chain back to origin' - only possible with traceability."), materials=['NR']),
 I('t3_trace_pct', 3, 'Natural rubber', 'Share of NR volume traced to that depth', 'pct', '%', 'higher', scored=False, find='percentage of natural rubber volume traced', where='CDP C1.24; sustainability report', materials=['NR']),
 I('t3_eudr', 3, 'Natural rubber', 'EU Deforestation Regulation readiness', 'enum', '', 'cat', 20, find='EUDR EU deforestation regulation compliance geolocation due diligence', where='Sustainability report - risks; CDP forests',
   req=('derived', 'AL exports + CoC s2', 'AL exports to Europe in small volumes, but tyre makers selling into the EU need EUDR evidence and brand-owners ask for it.'), materials=['NR']),
 I('t3_gpsnr', 3, 'Natural rubber', 'GPSNR membership / policy alignment', 'enum', '', 'cat', 15, find='Global Platform for Sustainable Natural Rubber GPSNR member policy', where='Natural rubber policy',
   req=('derived', 'Industry norm', 'GPSNR is the industry platform for natural-rubber sustainability.'), materials=['NR']),
 I('t3_smallholder', 3, 'Natural rubber', 'Smallholder / community programme', 'enum', '', 'cat', 15, find='smallholder farmers programme livelihoods community rubber growers indigenous', where='Sustainability report - value chain; CSR',
   req=('source', 'Supplier CoC s3', "Respect FPIC and run programmes 'for socio-economically vulnerable groups'."), materials=['NR']),
 I('t3_feedstock', 3, 'Feedstock', 'Origin disclosure for synthetic rubber / carbon black / steel feedstock', 'enum', '', 'cat', 10, find='feedstock origin crude oil coal tar iron ore steel mill supplier carbon black synthetic rubber', where='Rarely disclosed - ask the supplier directly',
   req=('source', 'Supplier CoC s5', "'Source minerals responsibly ... map the supply chain back to origin.'"), materials=['SR', 'CB', 'STEEL']),
]
for c in CAT:
    if c['kind'] == 'bool': c['scored'] = False

BUYER_CAT = [
 {'id': 'b_s12', 'label': 'Scope 1 + 2 emissions', 'unit': 'tCO2e', 'find': 'scope 1 scope 2 GHG emissions total'},
 {'id': 'b_s3', 'label': 'Scope 3 emissions (reported categories)', 'unit': 'tCO2e', 'find': 'scope 3 emissions categories total'},
 {'id': 'b_turn', 'label': 'Revenue from operations', 'unit': 'Rs crore', 'find': 'revenue from operations turnover'},
 {'id': 'b_nz', 'label': 'Net-zero target year', 'unit': 'year', 'find': 'net zero target year'},
 {'id': 'b_re', 'label': 'Renewable energy target', 'unit': '', 'find': 'renewable energy target 100% year'},
 {'id': 'b_sup_t', 'label': 'Supplier ESG assessment target', 'unit': '', 'find': 'significant suppliers assessed ESG target year'},
 {'id': 'b_vc', 'label': 'Value-chain partners assessed', 'unit': '%', 'find': 'value chain partners assessed environmental impacts percentage'},
 {'id': 'b_rating', 'label': 'ESG ratings held', 'unit': '', 'find': 'Sustainalytics MSCI CDP rating score'},
]

# ----------------------------------------------------------------------------------------------
# 2. Company registry + official-document directory
# ----------------------------------------------------------------------------------------------
def doc(id, title, type, fy, url, expect, status='directory', note=''):
    return {'id': id, 'title': title, 'type': type, 'fy': fy, 'url': url, 'expect': expect, 'status': status, 'note': note}
NSE = 'https://nsearchives.nseindia.com/'
AP = 'https://corporate.apollotyres.com/content/dam/orbit/apollo-corporate/sustainability-and-ethics/'
CE = 'https://www.ceat.com/content/dam/ceat/'
COMPANIES = [
 {'id': 'al', 'name': 'Ashok Leyland', 'legal': 'Ashok Leyland Limited', 'role': 'buyer', 'ticker': 'ASHOKLEY', 'bse': '500477', 'site': 'https://www.ashokleyland.com',
  'pages': ['https://www.ashokleyland.com/investor/sustainability'], 'docs': [
   doc('al_brsr26', 'BRSR FY2025-26 (with BRSR Core assurance)', 'brsr', 'FY26', NSE + 'corporate/BRSR_500477_20072026173605.pdf', ['B']),
   doc('al_sr25', 'Sustainability Report 2024-25', 'sr', 'FY25', 'https://www.ashokleyland.com/backend/wp-content/uploads/2025/10/Sustainability-Report-2024-25.pdf', ['B']),
   doc('al_coc', 'Supplier Code of Conduct (Jan 2024)', 'policy', 'FY24', 'https://www.ashokleyland.com/backend/wp-content/uploads/2024/04/Supplier-Code-of-Conduct-090124.pdf', ['B']),
   doc('al_proc', 'Supplier ESG Assessment and Development Process', 'policy', 'FY24', 'https://www.ashokleyland.com/backend/wp-content/uploads/2024/04/Supplier-ESG-Assessment-and-Development-Process-1.pdf', ['B']),
  ]},
 {'id': 'apollo', 'name': 'Apollo Tyres', 'legal': 'Apollo Tyres Limited', 'role': 'supplier', 'category': 'tyres', 'ticker': 'APOLLOTYRE', 'bse': '500877', 'site': 'https://corporate.apollotyres.com',
  'pages': ['https://corporate.apollotyres.com/en-in/sustainability-and-ethics/'], 'pathway': {'cut': 0.375, 'by': 2035, 'basis': 'evidence', 'note': 'Scope 3 -37.5% by FY35 vs FY25 (Apollo SR FY26 pp.17, 35).'}, 'docs': [
   doc('ap_sr26', 'Sustainability Report FY26', 'sr', 'FY26', AP + 'reports-new/2026/Apollo%20Tyres_SR_FY26_Final.pdf', [1, 2, 3]),
   doc('ap_ar26', 'Annual Report FY26 (contains BRSR)', 'brsr', 'FY26', NSE + 'annual_reports/AR_29578_APOLLOTYRE_2025_2026_A_11077364_06072026125039.pdf', [1, 2]),
   doc('ap_tgt26', 'Sustainability Targets (July 2026)', 'policy', 'FY26', AP + 'others/others/Sustainability%20Target_July2026.pdf', [1, 2]),
   doc('ap_nrp', 'Sustainable Natural Rubber Policy v3 (Dec 2025)', 'policy', 'FY26', AP + 'policy/policy/ASNRP_V3_English_1st%20Dec25.pdf', [2, 3]),
   doc('ap_sr24', 'ESG Report 2023-24', 'sr', 'FY24', AP + 'reports-new/2024/Sustainability%20Report-FY2024.pdf', [1, 2, 3]),
  ]},
 {'id': 'ceat', 'name': 'CEAT', 'legal': 'CEAT Limited', 'role': 'supplier', 'category': 'tyres', 'ticker': 'CEATLTD', 'bse': '500878', 'site': 'https://www.ceat.com',
  'pages': ['https://www.ceat.com/sustainability.html'], 'pathway': {'cut': 0.0, 'by': 2035, 'basis': 'none found', 'note': 'No quantified Scope 3 / Cat 1 target found; SBTi status inconsistent in the CDP response.'}, 'docs': [
   doc('ce_cdp25', 'CDP Climate / Forests response FY2025', 'cdp', 'FY25', CE + 'ceat-revemp/pdf/cdp-response-fy-2025.pdf', [1, 2, 3]),
   doc('ce_assur', 'GRI and BRSR assurance statement (SGS)', 'assurance', 'FY25', CE + 'ceat-revemp/pdf/gri-and-brsr-assurance-statement.pdf', [1]),
   doc('ce_nrp', 'Sustainable Natural Rubber Policy', 'policy', 'FY25', CE + 'pdf/sustainability-page/ceat-sustainable-natural-rubber-policy.pdf', [2, 3]),
   doc('ce_dma', 'Double Materiality Assessment Report', 'policy', 'FY25', CE + 'pdf/sustainability-page/ceat-double-materiality-report.pdf', [1, 2]),
   doc('ce_ar25', 'Integrated Annual Report FY25', 'sr', 'FY25', CE + 'pdf/CEATinsides210825Spreadwebupload1.pdf', [1, 2, 3]),
   doc('ce_ar26', 'Integrated Annual Report FY26 (BRSR inside)', 'sr', 'FY26', '', [1, 2, 3], 'manual', 'Could not be retrieved while researching - only the exchange cover letter was found. Download from ceat.com/investors or NSE and drop into data/reports/ceat/.'),
  ]},
 {'id': 'mrf', 'name': 'MRF', 'legal': 'MRF Limited', 'role': 'supplier', 'category': 'tyres', 'ticker': 'MRF', 'bse': '500290', 'site': 'https://www.mrftyres.com',
  'pages': ['https://www.mrftyres.com/investors'], 'pathway': {'cut': 0.075, 'by': 2028, 'basis': 'derived', 'note': 'Scope 1+2 intensity -25% by FY28 (FY23 base) applied to the 30% manufacturing share of a tyre footprint. No Scope 3 target found.'}, 'docs': [
   doc('mrf_brsr26', 'BRSR FY2025-26 (with BRSR Core assurance)', 'brsr', 'FY26', NSE + 'corporate/MRF_14072026183045_BRSR.pdf', [1, 2]),
   doc('mrf_db25', 'ESG Databook FY24-25', 'sr', 'FY25', 'https://www.mrftyres.com/downloads/ESG-Databook-FY24-25.pdf', [1, 2, 3]),
   doc('mrf_brsr25', 'BRSR FY2024-25', 'brsr', 'FY25', 'https://www.mrftyres.com/downloads/MRF-BRSR-FY-24-25.pdf', [1, 2]),
   doc('mrf_brp', 'Business Responsibility Policy', 'policy', 'FY25', 'https://www.mrftyres.com/downloads/Business-Responsibility-Policy.pdf', [2, 3]),
  ]},
]
CATEGORIES = {'tyres': {
  'name': 'Tyres', 'unit': 'tyre',
  'materials': [   # shares of a heavy-duty truck tyre. ASSUMED - replace with the supplier bill of materials / LCA.
    {'id': 'NR', 'name': 'Natural rubber', 'mass': 0.38, 'co2': 0.28, 'tier2': 'Dealers, traders, sheet / block processors', 'tier3': 'Smallholder farms and plantations (mostly SE Asia and Kerala)'},
    {'id': 'SR', 'name': 'Synthetic rubber', 'mass': 0.12, 'co2': 0.22, 'tier2': 'Petrochemical producers (SBR, BR)', 'tier3': 'Butadiene / styrene feedstock, crude and naphtha'},
    {'id': 'CB', 'name': 'Carbon black', 'mass': 0.24, 'co2': 0.25, 'tier2': 'Carbon-black makers', 'tier3': 'Carbon-black oil, coal tar'},
    {'id': 'STEEL', 'name': 'Steel cord & bead wire', 'mass': 0.14, 'co2': 0.17, 'tier2': 'Wire-rod drawers, cord makers', 'tier3': 'Steel mills, iron ore, coking coal'},
    {'id': 'FABRIC', 'name': 'Textile cord (nylon / polyester)', 'mass': 0.04, 'co2': 0.04, 'tier2': 'Yarn and fabric mills', 'tier3': 'Caprolactam / PTA / PET chips'},
    {'id': 'CHEM', 'name': 'Chemicals, oils, silica', 'mass': 0.08, 'co2': 0.04, 'tier2': 'Specialty-chemical suppliers', 'tier3': 'Mining (silica), petrochemicals'},
  ],
  'refs': [
    {'t': 'Tyres contain roughly 20-40% natural rubber; tyre industry uses over 70% of world natural rubber; ~90% of NR is grown in SE Asia; over 85% from smallholders', 'u': 'https://www.sustainalytics.com/esg-research/resource/investors-esg-blog/tire-supply-chains-face-rising-deforestation-risks-as-traceability-requirements-tighten'},
    {'t': "Only 55% of the world's largest tyre makers disclose NR traceability efforts (Sustainalytics)", 'u': 'https://www.sustainalytics.com/esg-research/resource/investors-esg-blog/tire-supply-chains-face-rising-deforestation-risks-as-traceability-requirements-tighten'},
    {'t': 'Retreaded truck tyre emits ~135 kg (63.6%) less CO2 than a new one -> a new truck tyre is roughly 210 kg CO2e (~3.7 kg per kg for a ~57 kg tyre). Used to anchor the 3.5 kg/kg default.', 'u': 'https://www.marangoni.com/premium-retreaded-tyres-outperformed-new-high-quality-tyres-in-a-new-life-cycle-analysis/'},
    {'t': 'SAE study: 1% fuel reduction per 3.1% rolling-resistance reduction for Class 8 tractor-trailers; heavy-duty vehicles use 15-30% of fuel to overcome rolling resistance', 'u': 'https://saemobilus.sae.org/content/2014-01-2425'},
  ]}}

# ----------------------------------------------------------------------------------------------
# 3. Research-seed evidence. NOTE: read through a summarising web reader, page numbers are the
#    printed page numbers it reported. Verbatim quotes were NOT captured -> verified=False.
#    The agent replaces these with quote-verified rows.
# ----------------------------------------------------------------------------------------------
SEED = []
def ev(co, ind, value, unit='', fy='FY26', doc='', loc='', note='', conf='seed', alt=False):
    SEED.append({'id': f'{co}:{ind}' + (':alt' if alt else ''), 'co': co, 'ind': ind, 'value': value, 'unit': unit, 'fy': fy, 'doc': doc, 'loc': loc, 'note': note, 'quote': None, 'verified': False, 'method': 'research-seed', 'status': 'seed', 'conf': conf, 'alt': alt})

# Apollo Tyres
ev('apollo', 't1_s12', 477049, 'tCO2e', doc='ap_sr26', loc='GHG table', note='Scope 1 268,478 + Scope 2 market-based 208,571. FY25 restated for SBTi boundary: 279,701 + 259,480.')
ev('apollo', 't1_re', 21.3, '%', doc='ap_sr26', loc='energy table', note='21.3% of total energy; 44.1% of electricity.')
ev('apollo', 't1_sbt', 'validated', '', doc='ap_sr26', loc='pp.17, 35', note='SBTi-validated; net zero FY50; Scope 1+2 -58.8% by FY35 and Scope 3 -37.5% by FY35, both vs FY25.')
ev('apollo', 't1_s3', 'total_only', '', doc='ap_sr26', loc='GHG table', note='Scope 3 total 2,883,783 tCO2e FY26 (FY25: 3,097,154). No category split seen in the pages read.')
ev('apollo', 't1_waste', 35725.6, 'MT', doc='ap_sr26', loc='waste table')
ev('apollo', 't1_landfill_mt', 1036, 'MT', doc='ap_sr26', loc='waste table')
ev('apollo', 't1_water', 1992889, 'kL', doc='ap_sr26', loc='water table')
ev('apollo', 't1_ltifr', 0.74, 'per mn hrs', doc='ap_sr26', loc='safety table', note='Basis (employees vs workers) not confirmed.')
ev('apollo', 't1_women', 12, '%', doc='ap_sr26', loc='workforce table')
ev('apollo', 't1_assur', 'unstated', '', doc='ap_sr26', loc='assurance statement', note='S.R. Batliboi, ISAE 3000 / 3410. Assurance LEVEL not seen in the pages read - could be better than shown.', conf='low')
ev('apollo', 't1_rating', 84, '/100', doc='ap_sr26', loc='p.26 ESG ratings', note="Report states EcoVadis 'Gold' with score 84. Medal and score should be re-checked together against the report.", conf='low')
ev('apollo', 't2_code', 78, '%', doc='ap_sr26', loc='p.13', note="'78% of upstream suppliers signed Apollo Tyres Sustainable Procurement Policy'.")
ev('apollo', 't2_nrpol', 97, '%', doc='ap_sr26', loc='p.13', note='97% of natural-rubber suppliers signed ASNRP.')
ev('apollo', 't2_assess_n', 130, 'suppliers', doc='ap_sr26', loc='p.23', note='Over 130 suppliers assessed on EcoVadis; 122 third-party audits (p.23); 120+ audited (p.13). Spend-% not disclosed in the pages read.')
ev('apollo', 't2_sust', 38.26, '%', doc='ap_sr26', loc='pp.18, 35', note='Target 40% by FY30; shown as in progress.')
ev('apollo', 't2_loc', 64, '%', doc='ap_sr26', loc='p.23', note='Share of sourcing budget spent with local suppliers.')
ev('apollo', 't2_s3c1', 'total_only', '', doc='ap_sr26', loc='GHG table', note='Cat 1 split not seen.')
ev('apollo', 't2_src_nr', True, '', doc='ap_sr26', loc='p.11', note='NR sourcing aligned to GPSNR; supplier policy ASNRP.')
ev('apollo', 't3_eudr', 'working', '', doc='ap_sr26', loc='p.4', note='Enhancing supply-chain traceability in line with EUDR, focused on natural rubber. No traceability % given.')
ev('apollo', 't3_gpsnr', 'aligned', '', doc='ap_nrp', loc='policy', note='Apollo Sustainable Natural Rubber Policy follows GPSNR components. Membership status not verified.')
# CEAT
ev('ceat', 't1_s12', 270336, 'tCO2e', 'FY25', doc='ce_assur', loc='assurance statement', note='Scope 1 100,208 + Scope 2 170,128. FY25 - the FY26 report could not be retrieved.', conf='low')
ev('ceat', 't1_s3', 'total_only', '', 'FY25', doc='ce_assur', loc='assurance statement', note='Scope 3 1,346,498 tCO2e (FY25).')
ev('ceat', 't1_re', 49.26, '%', 'FY24', doc='ce_cdp25', loc='CDP 3.6.2.4', note='49.26% from 1.96 mn GJ solar, wind, biomass.')
ev('ceat', 't1_re', 50.98, '%', 'FY24', doc='ce_cdp25', loc='CDP 3.6.1.26 Opp3', note='CONFLICT: same CDP response gives 50.98% elsewhere. Lower figure used for scoring.', alt=True)
ev('ceat', 't1_sbt', 'committed', '', 'FY25', doc='ce_cdp25', loc='CDP C2.1 / C3.5.4', note="CDP says 'committing to' the SBTi Net-Zero Standard (C2.1) but also net-zero pathway 'validated by' SBTi (C3.5.4). Inconsistent - scored as committed.", conf='low')
ev('ceat', 't1_assur', 'reasonable_core', '', 'FY25', doc='ce_assur', loc='SGS statement', note='SGS India, reasonable assurance on BRSR Core.')
ev('ceat', 't1_rating', 69, '/100', 'FY25', doc='ce_cdp25', loc='S&P CSA 2025', note='S&P Global CSA 69 (2025). Also NSE ESG rating 66 (Aspiring) and EcoVadis Silver (top 15%).')
ev('ceat', 't2_assess', 75, '%', 'FY25', doc='ce_cdp25', loc='C3.5.4', note='Supplier ESG audits cover 75% of procurement value.')
ev('ceat', 't2_assess_n', 80, 'suppliers', 'FY25', doc='ce_cdp25', loc='C2.2.2', note='Over 80 key suppliers ESG-assessed.')
ev('ceat', 't2_map', 'nr_only', '', 'FY25', doc='ce_cdp25', loc='C1.24', note='Highest tier mapped = Tier 1. 100% of Tier 1 rubber suppliers mapped. Smallholders relevant but not included.')
ev('ceat', 't2_sust', 30.5, '%', 'FY24', doc='ce_cdp25', loc='3.6.1.25', note='30.5% by March 2024; target 40% by 2030.')
ev('ceat', 't2_loc', 71, '%', 'FY25', doc='ce_cdp25', loc='C2.2.2', note='71% of raw materials procured locally, including 20% from indigenous communities in NE India.')
ev('ceat', 't2_src_nr', True, '', 'FY25', doc='ce_cdp25', loc='C1.22 / C1.24', note='124,937 t of rubber sourced; rubber is 21-30% of procurement spend; over 120 NR suppliers.')
ev('ceat', 't3_trace', 'mill', '', 'FY25', doc='ce_cdp25', loc='C1.24.7', note='100% of NR volume from contracted suppliers traced to processing facility (mill) level; traders to factory level. Farm level not reached.')
ev('ceat', 't3_trace_pct', 100, '%', 'FY25', doc='ce_cdp25', loc='C1.24.7')
ev('ceat', 't3_eudr', 'working', '', 'FY24', doc='ce_cdp25', loc='C3.1 Forests', note='EUDR compliance targeted for December 2024 - current status not seen.', conf='low')
ev('ceat', 't3_gpsnr', 'own', '', 'FY25', doc='ce_nrp', loc='policy', note='CEAT Sustainable Natural Rubber Policy; GPSNR membership not seen.')
ev('ceat', 't3_smallholder', 'programme', '', 'FY25', doc='ce_cdp25', loc='C2.2.2', note='20% of raw-material procurement from indigenous communities in NE India (inclusive sourcing).', conf='low')
# MRF
ev('mrf', 't1_s12', 1153592, 'tCO2e', doc='mrf_brsr26', loc='P6 Essential 7', note='Scope 1 579,562 + Scope 2 574,030.')
ev('mrf', 't1_int', 37.64, 'tCO2e/Rs cr', doc='mrf_brsr26', loc='P6 Essential 7', note='Reported intensity per Rs crore of turnover.')
ev('mrf', 't1_energy', 9850326, 'GJ', doc='mrf_brsr26', loc='p.24 energy table')
ev('mrf', 't1_energy_re', 1455818, 'GJ', doc='mrf_brsr26', loc='p.24 energy table', note='Renewable sub-total. 30% of electricity via renewable PPAs (p.7).')
ev('mrf', 't1_sbt', 'own_nz', '', doc='mrf_brsr26', loc='pp.5, 7', note='Carbon neutral (Scope 1+2) by FY2050 and 25% intensity cut by FY28 (FY23 base). SBTi not mentioned.')
ev('mrf', 't1_waste', 79332, 'MT', doc='mrf_brsr26', loc='P6 Essential 9')
ev('mrf', 't1_landfill_mt', 5461, 'MT', doc='mrf_brsr26', loc='P6 Essential 9')
ev('mrf', 't1_water', 3096914, 'kL', doc='mrf_brsr26', loc='P6 Essential 3')
ev('mrf', 't1_ltifr', 0.47, 'per mn hrs', doc='mrf_brsr26', loc='P3 Essential 11', note='Workers (employees: 0.23). Workers figure used - the more conservative one.')
ev('mrf', 't1_women', 0.81, '%', doc='mrf_brsr26', loc='P3 Essential 1')
ev('mrf', 't1_assur', 'reasonable_core', '', doc='mrf_brsr26', loc='cover letter', note='Reasonable assurance on BRSR Core (SGS).')
ev('mrf', 't2_iso', 42, '%', doc='mrf_brsr26', loc='p.12', note='42% of inputs by value from vendors with ISO 14001.')
ev('mrf', 't2_msme', 5.82, '%', doc='mrf_brsr26', loc='p.33', note='FY25: 5%.')

SEED = [r for r in SEED if r]

# ----------------------------------------------------------------------------------------------
# 4. Buyer profile - Ashok Leyland
# ----------------------------------------------------------------------------------------------
def bsrc(t, u=''): return {'t': t, 'u': u}
BUYER = {
 'al': {
  'name': 'Ashok Leyland', 'fy': 'FY26', 'turnover_cr': 44007.03,
  'facts': [
   {'k': 'Scope 1+2 emissions FY26', 'v': 82477.18, 'u': 'tCO2e', 's': 'Earlier knowledge base (BRSR FY26 p.97-98)'},
   {'k': 'Scope 3, reported categories FY26', 'v': 161436.97, 'u': 'tCO2e', 's': 'BRSR FY26 p.103. Reported categories do NOT include purchased goods (Cat 1) or use of sold products (Cat 11).'},
   {'k': 'Value-chain partners assessed for environmental impact FY26', 'v': 75.15, 'u': '%', 's': 'BRSR FY26 p.104'},
   {'k': 'Inputs sourced within India FY26', 'v': 98.51, 'u': '%', 's': 'BRSR FY26 p.105'},
   {'k': 'Sustainalytics ESG Risk Rating', 'v': 13.1, 'u': 'Low risk', 's': 'Sustainalytics public page (Dec 2026)'},
   {'k': 'MSCI / LSEG', 'v': 'BBB / 67', 'u': '', 's': 'As shown on company website'},
  ],
  'targets': [
   {'id': 'nz', 'name': 'Net zero, all scopes', 'year': 2048, 'src': "BRSR FY26 p.77; Supplier ESG Process doc", 'kind': 'climate'},
   {'id': 're', 'name': '100% renewable energy (RE100)', 'year': 2030, 'status': '77% FY26', 'src': 'BRSR FY26 p.77', 'kind': 'climate'},
   {'id': 'sup', 'name': '100% significant suppliers assessed on ESG', 'year': 2025, 'status': '75.15% of value-chain partners assessed (FY26)', 'src': 'AL Supplier ESG Assessment and Development Process', 'kind': 'supply'},
   {'id': 'land', 'name': 'Zero waste to landfill', 'year': 'ongoing', 'status': '0 MT FY26', 'src': 'BRSR FY26 p.101', 'kind': 'waste'},
   {'id': 'defor', 'name': 'No illegal deforestation in supply chain', 'year': 'CoC', 'status': 'Required of suppliers', 'src': 'Supplier Code of Conduct s2', 'kind': 'nature'},
  ],
  'process': [
   'Step 1 - identify significant suppliers: annual purchase volume and the top 80% of spend; also critical and non-substitutable suppliers.',
   'Step 2 - training and a self-assessment for new significant suppliers.',
   'Step 3 - BRSR Core self-assessment (E, S and G), validated by site visit or online.',
   'Step 4 - risk-based audit and corrective action; major non-conformities need an action plan in 7 days; follow-up audit after 90 days.',
   "Gap in AL's own process: it states no requirement for Tier 2 / Tier 3 suppliers beyond 'encourage suppliers to cascade the Code'. The Code does require Tier 1-4 safety compliance and origin mapping 'on request'.",
  ],
  'sources': [
   bsrc('Ashok Leyland Supplier Code of Conduct', 'https://www.ashokleyland.com/backend/wp-content/uploads/2024/04/Supplier-Code-of-Conduct-090124.pdf'),
   bsrc('Ashok Leyland Supplier ESG Assessment and Development Process', 'https://www.ashokleyland.com/backend/wp-content/uploads/2024/04/Supplier-ESG-Assessment-and-Development-Process-1.pdf'),
   bsrc('Ashok Leyland BRSR FY2025-26', 'https://nsearchives.nseindia.com/corporate/BRSR_500477_20072026173605.pdf'),
  ],
  'assumptions': {   # ALL ILLUSTRATIVE - editable in the app
   'vehicles': 185000, 'tyres_per_vehicle': 7, 'kg_per_tyre': 38, 'price_per_tyre': 11000,
   'procurement_share_rev': 0.70, 'ef_base': 3.5, 'rm_share': 0.62, 'mfg_share': 0.30, 'sust_k': 0.5, 'mfg_elec': 0.6,
   'veh_life_tco2': 350, 'rr_ratio': 3.1, 'sust_risk_total': 13.1, 'sc_share_of_risk': 0.20, 'tyre_risk_mult': 1.5, 'mgmt_gain': 0.5,
  },
 }
}

def main():
    os.makedirs(D, exist_ok=True)
    out = {'tiers': TIERS, 'catalogue': CAT, 'buyer_catalogue': BUYER_CAT, 'companies': COMPANIES, 'categories': CATEGORIES, 'buyers': BUYER, 'seed': SEED}
    for k, v in out.items():
        json.dump(v, open(os.path.join(D, f'{k}.json'), 'w'), indent=1, ensure_ascii=False)
    json.dump(out, open(os.path.join(D, 'bundle.json'), 'w'), ensure_ascii=False)
    open(os.path.join(D, 'seed.js'), 'w').write('window.SEED = ' + json.dumps(out, ensure_ascii=False) + ';\n')
    print('indicators', len(CAT), 'scored', sum(1 for c in CAT if c['scored']), 'seed rows', len(SEED))

if __name__ == '__main__':
    main()
