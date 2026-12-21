#!/usr/bin/env python3
"""Compare Android default and Czech resource XML for names and placeholders."""
import argparse
import collections
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# printf specifiers, handling indexed and unindexed arguments; exclude %% and %n.
PRINTF = re.compile(r'%(?:([1-9]\d*)\$)?[-#+ 0,(]*\d*(?:\.\d+)?(?:[tT])?([a-zA-Z%])')
BRACED = re.compile(r'\$\{[A-Za-z_][\w.]*\}|(?<!\$)\{[A-Za-z_][\w.]*\}')

def placeholders(text):
    tokens = []
    for match in PRINTF.finditer(text):
        if match.group(2) not in ('%', 'n'):
            tokens.append(('%'+(match.group(1)+'$' if match.group(1) else '')+match.group(2)))
    tokens.extend(BRACED.findall(text))
    return dict(collections.Counter(tokens))

def extract(path):
    root = ET.parse(path).getroot()
    if root.tag != 'resources':
        raise ValueError(f'{path}: expected <resources> root')
    result, duplicates, empty = {}, [], []
    for element in root:
        if element.tag not in ('string', 'string-array', 'plurals'):
            continue
        name = element.get('name')
        if not name:
            raise ValueError(f'{path}: <{element.tag}> without name')
        if name in result:
            duplicates.append(name)
        if element.tag == 'string':
            values = {'': ''.join(element.itertext()).strip()}
        elif element.tag == 'string-array':
            values = {str(i): ''.join(item.itertext()).strip() for i,item in enumerate(element.findall('item'))}
        else:
            values = {item.get('quantity', f'item-{i}'): ''.join(item.itertext()).strip() for i,item in enumerate(element.findall('item'))}
        for key, value in values.items():
            if not value:
                empty.append(name+(f'[{key}]' if key else ''))
        result[name] = {'type':element.tag, 'values':values, 'translatable':element.get('translatable') != 'false'}
    return result, duplicates, empty

def compare(original, translated):
    base, bd, be = extract(original)
    target, td, te = extract(translated)
    required = {k:v for k,v in base.items() if v['translatable']}
    report = {'duplicate_original':bd, 'duplicate_translation':td,
              'empty_original':be, 'empty_translation':te,
              'missing_translation': sorted(required.keys()-target.keys()),
              'extra_translation': sorted(target.keys()-base.keys()),
              'type_mismatches':[], 'item_mismatches':[], 'placeholder_mismatches':[]}
    for name in sorted(required.keys() & target.keys()):
        a,b=required[name],target[name]
        if a['type'] != b['type']:
            report['type_mismatches'].append(name)
            continue
        if set(a['values']) != set(b['values']):
            report['item_mismatches'].append({'name':name,'original':sorted(a['values']),'translated':sorted(b['values'])})
        for key in a['values'].keys() & b['values'].keys():
            ap,bp=placeholders(a['values'][key]),placeholders(b['values'][key])
            if ap != bp:
                report['placeholder_mismatches'].append({'name':name,'item':key,'original':ap,'translated':bp})
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original',type=Path)
    parser.add_argument('translation',type=Path)
    parser.add_argument('--json',dest='json_output',type=Path)
    args=parser.parse_args()
    try:
        report=compare(args.original,args.translation)
    except (OSError,ET.ParseError,ValueError) as error:
        print(f'ERROR: {error}',file=sys.stderr)
        return 2
    data=json.dumps(report,ensure_ascii=False,indent=2)
    print(data)
    if args.json_output:
        args.json_output.parent.mkdir(parents=True,exist_ok=True)
        args.json_output.write_text(data+'\n',encoding='utf-8')
    return 1 if any(report.values()) else 0

if __name__ == '__main__':
    sys.exit(main())
