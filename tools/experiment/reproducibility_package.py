"""Portable, deterministic, integrity-checked experiment ZIP packages.

This format checks integrity, not authorship or truth of metadata. Untrusted
archives are read in memory; no extraction to the filesystem is performed.
"""
import base64
import binascii
import copy
import hashlib
import io
import json
import os
from pathlib import PurePosixPath
import re
import stat
import sys
import tempfile
import zipfile

from . import paired_metric_series as paired
from .digest import canonical, load_json

MAX_FILES = 100
MAX_CONTENT = 10_000_000
MAX_ARCHIVE = 11_000_000
MAX_MANIFEST = 200_000
_COMPONENT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')
_MEDIA = re.compile(r'^[a-z0-9][a-z0-9.+-]*/[a-z0-9][a-z0-9.+-]*$')
_HASH = re.compile(r'^[0-9a-f]{64}$')
_REVISION = re.compile(r'^(?:[0-9a-f]{40}|[0-9a-f]{64})$')
_RESERVED = {'con', 'prn', 'aux', 'nul'} | {f'{name}{n}' for name in ('com','lpt') for n in range(1,10)}


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _path(path):
    if type(path) is not str or not path or len(path) > 512 or path.startswith('/') or '\\' in path:
        raise ValueError('invalid artifact path')
    parts = path.split('/')
    if any(not _COMPONENT.fullmatch(part) or part.endswith('.') or part.split('.')[0].lower() in _RESERVED for part in parts):
        raise ValueError('invalid artifact path component')
    return path


def _media(value):
    if type(value) is not str or len(value) > 127 or not _MEDIA.fullmatch(value):
        raise ValueError('invalid media type')
    return value


def _metadata(value):
    fields = {'title','description','model','engine_version','revision','seed'}
    if type(value) is not dict or set(value) != fields:
        raise ValueError('invalid metadata fields')
    title, desc = value['title'], value['description']
    if type(title) is not str or not 1 <= len(title) <= 200 or type(desc) is not str or len(desc) > 4096:
        raise ValueError('invalid title or description')
    revision = value['revision']
    if revision is not None and (type(revision) is not str or not _REVISION.fullmatch(revision)):
        raise ValueError('revision must be a full lowercase Git object ID or null')
    return {'title':title, 'description':desc, 'model':paired._name(value['model']),
            'engine_version':paired._name(value['engine_version']), 'revision':revision,
            'seed':paired._u64(value['seed']) if value['seed'] is not None else None}


def _lineage(value):
    if type(value) is not dict or set(value) != {'operation','parents','parameters'}:
        raise ValueError('invalid lineage')
    operation = paired._name(value['operation'])
    parents = value['parents']
    if type(parents) is not list or len(parents) > 100 or any(type(p) is not str or not _HASH.fullmatch(p) for p in parents):
        raise ValueError('invalid parent hashes')
    if type(value['parameters']) is not dict:
        raise ValueError('invalid lineage parameters')
    canonical(value['parameters'])
    return {'operation':operation, 'parents':list(parents), 'parameters':copy.deepcopy(value['parameters'])}


def _files(files):
    if type(files) is not list or len(files) > MAX_FILES:
        raise ValueError('invalid file count')
    result, names, total = [], set(), 0
    for item in files:
        if type(item) is not dict or set(item) != {'path','media_type','content'}:
            raise ValueError('invalid artifact fields')
        path, media, content = _path(item['path']), _media(item['media_type']), item['content']
        if type(content) is not bytes:
            raise ValueError('artifact content must be bytes')
        if path.casefold() in names:
            raise ValueError('artifact paths must be distinct, ignoring case')
        names.add(path.casefold())
        total += len(content)
        if total > MAX_CONTENT:
            raise ValueError('artifact bytes exceed limit')
        result.append({'path':path,'media_type':media,'content':content})
    # Avoid file/directory ambiguity on case-insensitive filesystems.
    spelling = {}
    for item in result:
        parts = item['path'].split('/')
        for i in range(1, len(parts) + 1):
            prefix = '/'.join(parts[:i])
            folded = prefix.casefold()
            if folded in spelling and spelling[folded] != prefix:
                raise ValueError('path spelling differs only by case')
            spelling[folded] = prefix
    for path in names:
        parts = path.split('/')
        if any('/'.join(parts[:i]) in names for i in range(1,len(parts))):
            raise ValueError('artifact path conflicts with a directory')
    return sorted(result, key=lambda row:row['path'])


def _info(name):
    info = zipfile.ZipInfo(name, date_time=(1980,1,1,0,0,0))
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    return info


def _build(metadata, files, lineage):
    metadata, files, lineage = _metadata(metadata), _files(files), _lineage(lineage)
    manifest = {'format_version':1,'kind':'abmseed-reproducibility-package', 'metadata':metadata,'lineage':lineage,
                'files':[{'path':f['path'],'media_type':f['media_type'],'size':len(f['content']),
                          'sha256':_hash(f['content'])} for f in files]}
    manifest_bytes = canonical(manifest)
    if len(manifest_bytes) > MAX_MANIFEST:
        raise ValueError('manifest exceeds limit')
    output = io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_STORED,allowZip64=False) as archive:
        archive.writestr(_info('manifest.json'),manifest_bytes)
        for item in files:
            archive.writestr(_info('files/'+item['path']),item['content'])
    data = output.getvalue()
    if len(data) > MAX_ARCHIVE:
        raise ValueError('archive exceeds limit')
    return data


def create(metadata, files):
    return _build(metadata,files,{'operation':'create','parents':[],'parameters':{}})


def _parse(blob):
    if type(blob) is not bytes or len(blob) > MAX_ARCHIVE:
        raise ValueError('invalid archive bytes or size')
    try:
        with zipfile.ZipFile(io.BytesIO(blob),'r') as archive:
            infos = archive.infolist()
            names = [i.filename for i in infos]
            if not 1 <= len(infos) <= MAX_FILES+1 or len(set(names)) != len(names) or names[0] != 'manifest.json':
                raise ValueError('invalid or duplicate archive entries')
            for info in infos:
                mode = info.external_attr >> 16
                if (info.is_dir() or info.compress_type != zipfile.ZIP_STORED or info.flag_bits & 1 or
                        info.file_size != info.compress_size or (stat.S_IFMT(mode) not in (0,stat.S_IFREG))):
                    raise ValueError('unsupported archive entry')
            manifest_info = infos[0]
            if manifest_info.file_size > MAX_MANIFEST:
                raise ValueError('manifest exceeds limit')
            manifest_bytes = archive.read(manifest_info)
            manifest = load_json(io.StringIO(manifest_bytes.decode('utf-8')))
            if canonical(manifest) != manifest_bytes or type(manifest) is not dict or set(manifest) != {'format_version','kind','metadata','lineage','files'}:
                raise ValueError('invalid or noncanonical manifest')
            if type(manifest['format_version']) is not int or manifest['format_version'] != 1 or manifest['kind'] != 'abmseed-reproducibility-package':
                raise ValueError('unsupported package format')
            if canonical(_metadata(manifest['metadata'])) != canonical(manifest['metadata']) or canonical(_lineage(manifest['lineage'])) != canonical(manifest['lineage']):
                raise ValueError('noncanonical metadata or lineage')
            records = manifest['files']
            if type(records) is not list or len(records) != len(infos)-1:
                raise ValueError('manifest file count differs')
            files, total = [], 0
            for rec, info in zip(records,infos[1:]):
                if type(rec) is not dict or set(rec) != {'path','media_type','size','sha256'}:
                    raise ValueError('invalid file entry')
                path, media = _path(rec['path']), _media(rec['media_type'])
                if info.filename != 'files/'+path or type(rec['size']) is not int or rec['size'] < 0 or rec['size'] != info.file_size:
                    raise ValueError('artifact name or size differs')
                if type(rec['sha256']) is not str or not _HASH.fullmatch(rec['sha256']):
                    raise ValueError('invalid artifact hash')
                total += info.file_size
                if total > MAX_CONTENT:
                    raise ValueError('artifact bytes exceed limit')
                content = archive.read(info)
                if _hash(content) != rec['sha256']:
                    raise ValueError('artifact hash differs')
                files.append({'path':path,'media_type':media,'content':content})
            if _files(files) != files:
                raise ValueError('noncanonical file order')
            return copy.deepcopy(manifest),files
    except (zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeDecodeError, EOFError, RuntimeError, OSError) as exc:
        raise ValueError('invalid ZIP package') from exc


def inspect(blob):
    return _parse(blob)[0]


def validate(blob):
    _parse(blob)
    return True


def digest(blob):
    _parse(blob)
    return _hash(blob)


def metadata(blob):
    return inspect(blob)['metadata']


def lineage(blob):
    return inspect(blob)['lineage']


def files(blob):
    return inspect(blob)['files']


def paths(blob):
    return [item['path'] for item in files(blob)]


def get(blob, path):
    path = _path(path)
    for item in _parse(blob)[1]:
        if item['path'] == path:
            return item['content']
    raise ValueError('artifact not present')


def read_text(blob, path):
    try:
        return get(blob,path).decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('artifact is not UTF-8') from exc


def read_json(blob, path):
    return load_json(io.StringIO(read_text(blob,path)))


def size_summary(blob):
    manifest = inspect(blob)
    return {'files':len(manifest['files']), 'content_bytes':sum(f['size'] for f in manifest['files']),
            'archive_bytes':len(blob)}


def hashes(blob):
    return {item['path']:item['sha256'] for item in files(blob)}


def duplicate_contents(blob):
    groups = {}
    for item in files(blob):
        groups.setdefault((item['sha256'],item['size']),[]).append(item['path'])
    return [group for group in groups.values() if len(group)>1]


def list_media(blob, media_type):
    media_type = _media(media_type)
    return [item['path'] for item in files(blob) if item['media_type']==media_type]


def list_prefix(blob, prefix):
    prefix = _path(prefix)
    return [item['path'] for item in files(blob) if item['path']==prefix or item['path'].startswith(prefix+'/')]


def directories(blob):
    result = set()
    for path in paths(blob):
        parent = PurePosixPath(path).parent
        while str(parent) != '.':
            result.add(str(parent))
            parent = parent.parent
    return sorted(result)


def compare(left, right):
    first,second = inspect(left),inspect(right)
    a = {row['path']:(row['sha256'],row['media_type']) for row in first['files']}
    b = {row['path']:(row['sha256'],row['media_type']) for row in second['files']}
    return {'added':sorted(set(b)-set(a)), 'removed':sorted(set(a)-set(b)),
            'modified':sorted(p for p in a.keys() & b.keys() if a[p]!=b[p]),
            'unchanged':sorted(p for p in a.keys() & b.keys() if a[p]==b[p]),
            'metadata_equal':first['metadata']==second['metadata']}


def _derived(blob, artifacts, operation, parameters, new_metadata=None):
    manifest,_ = _parse(blob)
    return _build(manifest['metadata'] if new_metadata is None else new_metadata,artifacts,
                  {'operation':operation,'parents':[_hash(blob)],'parameters':parameters})


def add(blob, path, media_type, content):
    _,artifacts = _parse(blob)
    artifacts.append({'path':path,'media_type':media_type,'content':content})
    return _derived(blob,artifacts,'add',{'path':_path(path)})


def add_text(blob, path, text, media_type='text/plain'):
    if type(text) is not str:
        raise ValueError('text must be a string')
    return add(blob,path,media_type,text.encode('utf-8'))


def add_json(blob, path, value):
    return add(blob,path,'application/json',canonical(value)+b'\n')


def remove(blob, path):
    path = _path(path)
    _,artifacts = _parse(blob)
    if path not in {item['path'] for item in artifacts}:
        raise ValueError('artifact not present')
    return _derived(blob,[f for f in artifacts if f['path']!=path],'remove',{'path':path})


def rename(blob, old, new):
    old,new = _path(old),_path(new)
    _,artifacts = _parse(blob)
    if old not in {item['path'] for item in artifacts}:
        raise ValueError('artifact not present')
    for item in artifacts:
        if item['path']==old:
            item['path']=new
    return _derived(blob,artifacts,'rename',{'old':old,'new':new})


def select(blob, selected):
    if type(selected) is not list or any(type(p) is not str for p in selected) or len(selected)!=len(set(selected)):
        raise ValueError('paths must be distinct')
    selected = {_path(path) for path in selected}
    _,artifacts = _parse(blob)
    if not selected <= {item['path'] for item in artifacts}:
        raise ValueError('artifact not present')
    return _derived(blob,[f for f in artifacts if f['path'] in selected],'select',{'paths':sorted(selected)})


def set_metadata(blob, value):
    _,artifacts = _parse(blob)
    return _derived(blob,artifacts,'metadata',{},new_metadata=value)


def merge(packages, value):
    if type(packages) is not list or not 1 <= len(packages) <= 100:
        raise ValueError('packages must be a nonempty list')
    artifacts, parents, total = [], [], 0
    for blob in packages:
        _,items = _parse(blob)
        total += sum(len(item['content']) for item in items)
        if len(artifacts) + len(items) > MAX_FILES or total > MAX_CONTENT:
            raise ValueError('merged package exceeds limits')
        artifacts.extend(items)
        parents.append(_hash(blob))
    return _build(value,artifacts,{'operation':'merge','parents':parents,'parameters':{}})


def save(path, blob, overwrite=False):
    if type(overwrite) is not bool:
        raise ValueError('overwrite must be boolean')
    _parse(blob)
    directory,temp = os.path.dirname(os.path.abspath(path)),None
    try:
        with tempfile.NamedTemporaryFile(mode='wb',dir=directory,prefix='.abmseed-package-',delete=False) as stream:
            temp=stream.name
            stream.write(blob)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(temp,path)
            temp=None
        else:
            os.link(temp,path)
    finally:
        if temp is not None:
            os.unlink(temp)


def load(path):
    with open(path,'rb') as stream:
        blob=stream.read(MAX_ARCHIVE+1)
    _parse(blob)
    return blob


def _decode(value):
    if type(value) is not str or len(value) > 4*((MAX_ARCHIVE+2)//3):
        raise ValueError('invalid base64 input')
    try:
        data=base64.b64decode(value,validate=True)
    except (binascii.Error,ValueError) as exc:
        raise ValueError('invalid base64 input') from exc
    if base64.b64encode(data).decode('ascii') != value:
        raise ValueError('base64 must be canonical')
    return data


def _encode(blob):
    return base64.b64encode(blob).decode('ascii')


def main():
    commands = {'inspect':inspect,'validate':validate,'digest':digest,'metadata':metadata,'lineage':lineage,
                'files':files,'paths':paths,'size-summary':size_summary,'hashes':hashes,
                'duplicate-contents':duplicate_contents,'directories':directories}
    if len(sys.argv)!=2 or sys.argv[1] not in (*commands,'create','get','read-text','read-json','list-media','list-prefix','compare','add','remove','rename','select','set-metadata','merge'):
        raise SystemExit('usage: python -m tools.experiment.reproducibility_package OPERATION < request.json')
    request=load_json(sys.stdin)
    if type(request) is not dict:
        raise ValueError('request must be an object')
    command=sys.argv[1]
    if command=='create':
        artifacts=[{'path':f['path'],'media_type':f['media_type'],'content':_decode(f['content_base64'])} for f in request['files']]
        result=_encode(create(request['metadata'],artifacts))
    elif command=='merge':
        result=_encode(merge([_decode(v) for v in request['packages']],request['metadata']))
    elif command=='compare':
        result=compare(_decode(request['left']),_decode(request['right']))
    else:
        blob=_decode(request['package'])
        if command in commands:
            result=commands[command](blob)
        elif command=='get':
            result=_encode(get(blob,request['path']))
        elif command=='read-text':
            result=read_text(blob,request['path'])
        elif command=='read-json':
            result=read_json(blob,request['path'])
        elif command=='list-media':
            result=list_media(blob,request['media_type'])
        elif command=='list-prefix':
            result=list_prefix(blob,request['prefix'])
        elif command=='add':
            result=_encode(add(blob,request['path'],request['media_type'],_decode(request['content_base64'])))
        elif command=='remove':
            result=_encode(remove(blob,request['path']))
        elif command=='rename':
            result=_encode(rename(blob,request['old'],request['new']))
        elif command=='select':
            result=_encode(select(blob,request['paths']))
        else:
            result=_encode(set_metadata(blob,request['metadata']))
    json.dump(result,sys.stdout,ensure_ascii=False,allow_nan=False)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
