"""Bind one-sided coastal descriptions to the reviewed Melet original."""
import copy,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
AUDIT='research/solomon-melet-2010-coastal-confinement-scope-audit.json'
AUDIT_SHA='19ae4bc6cdb44bbd9ffa21812f3008cf972f5d10d649a34786f7328aa16190f5'
SOURCE_SHA='67fab301db144177198c82d270f3f35c442e86eddd313e7ce07b4f3ced3915a9'

def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def validate_row(row,audit=None):
    reviewed=json.loads((ROOT/AUDIT).read_bytes())
    if digest(AUDIT)!=AUDIT_SHA or (audit is not None and audit!=reviewed):raise ValueError('Changed reviewed Solomon confinement supports')
    if digest(reviewed['source_document_file'])!=SOURCE_SHA or (ROOT/reviewed['source_document_file']).stat().st_size!=6044085:raise ValueError('Changed Solomon confinement original source')
    for key in ['acquisition','protocol']:
        if digest(reviewed[key+'_file'])!=reviewed[key+'_sha256']:raise ValueError('Changed Solomon confinement provenance or protocol')
    for i,source in enumerate(reviewed['measurements']):
        if source['id']==row.get('id'):
            expected=copy.deepcopy(source);expected['original_regional_context'].update(audit_file=AUDIT,audit_sha256=AUDIT_SHA,audit_pointer=f'/measurements/{i}')
            if row!=expected:raise ValueError('Solomon coastal confinement promoted or source identity changed')
            return
    raise ValueError('Unknown Solomon coastal confinement description')
