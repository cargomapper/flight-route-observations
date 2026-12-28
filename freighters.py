"""Historical freighter evidence. Never infer load, operator or availability."""
from collections import Counter

# Official references checked 2026-12-28. Historical model evidence only.
# https://dac.gouvernement.lu/dam-assets/documents/navigabilit%C3%A9/releve-aeronefs/relev-aronefs-10-03-2026.pdf
# https://cargoair.bg/downloads/Cargo-Air-Certificate-1.pdf (AOC BG 31)
# https://registry.faa.gov/AircraftInquiry/Search/NNumberResult?nNumberTxt=573UP
# https://registry.faa.gov/aircraftinquiry/Search/NNumberResult?nNumberTxt=622UP
VERSION = '2026-12-28.1'
FLEET = {
    'B744': 'LX-ICL LX-JCV LX-KCL LX-LCL LX-MCL LX-NCL LX-OCV LX-RCV LX-SCV LX-TCV LX-UCV LX-VCV LX-WCV LX-YCV N573UP',
    'B748': 'LX-VCA LX-VCB LX-VCC LX-VCD LX-VCE LX-VCF LX-VCG LX-VCH LX-VCI LX-VCJ LX-VCK LX-VCL LX-VCM LX-VCN N622UP',
    'B733': 'LZ-CGQ',
    'B734': 'LZ-CGT LZ-CGU LZ-CGV LZ-CGX LZ-CGW LZ-CGY',
    'B738': 'LZ-CGA LZ-CGB LZ-CGC LZ-CGD LZ-CGE',
}
HEX = {'N573UP':'a75b5e', 'N622UP':'a81f7b'}
INDEX = {reg.replace('-', ''): model for model, regs in FLEET.items() for reg in regs.split()}


def match(doc, address):
    reg = doc.get('r')
    if not isinstance(reg, str) or not reg.isascii():
        return False
    reg = reg.strip().upper()
    if reg.startswith(('LX-', 'LZ-')):
        reg = reg[:2] + reg[3:]
    return (reg in INDEX and INDEX[reg] == doc.get('t')
            and HEX.get(reg, address) == address
            and str(doc.get('icao', address)).lower() == address)


def report(days, qualify):
    # No mixed-type data or historical pre-classification days in this pool.
    rows = {day: item['routes'] for day, item in days.items()
            if item.get('version') == VERSION}
    qualified = qualify(rows)
    traces = Counter()
    for day in rows:
        traces.update(days[day].get('traces',{}))
    totals = Counter()
    for groups in rows.values():
        for key, samples in groups.items():
            totals[key.split('-')[-1]] += len(samples)
    return dict(review_only=True, version=VERSION, screened_days=sorted(rows),
                traces=dict(traces), reference_aircraft=len(INDEX), observations=sum(totals.values()),
                observations_by_type=dict(totals), candidates=len(qualified),
                routes={key:{k: row[k] for k in ('samples','dates','median_nm','median_minutes')}
                        for key, row in qualified.items()})
