import os
import sys
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'03-Src'))
import demo_cues

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(demo_cues,'DOCUMENT',tmp_path/'config'/'astra-demo-cues.md')
    monkeypatch.setattr(demo_cues,'PREFERRED_DIR',tmp_path/'03-【提词器】'/'【当前提词器】')
    app=FastAPI();app.include_router(demo_cues.router)
    return TestClient(app)

def test_initial_original_speech_and_read_only_fallback(client):
    snapshot=client.get('/api/astra/demo-cues').json()
    assert len(snapshot['entries'])==34
    assert snapshot['entries'][0]['id']=='intro'
    assert snapshot['entries'][0]['text']=='下面给各位领导直接演示真实的系统。'
    assert not demo_cues.DOCUMENT.exists()
    assert not demo_cues.last_valid_path().exists()
    assert all('听不清' not in e['text'] for e in snapshot['entries'])

def test_edit_persists_only_target_and_rejects_stale_document(client):
    old=client.get('/api/astra/demo-cues').json()
    payload={'revision':old['revision'],'id':'intro','text':'新的讲解\n第二行。'}
    response=client.put('/api/astra/demo-cues',json=payload)
    assert response.status_code==200
    new=response.json()
    assert new['entries'][0]['text']==payload['text']
    assert new['entries'][1:]==old['entries'][1:]
    assert demo_cues.DOCUMENT.exists()
    assert client.put('/api/astra/demo-cues',json=payload).status_code==409
    assert client.get('/api/astra/demo-cues').json()==new

@pytest.mark.parametrize('text',['','   ','## inject · 标题\n正文','##\t【P4】\n正文','字'*4001,None])
def test_invalid_edits_never_create_file(client,text):
    old=client.get('/api/astra/demo-cues').json()
    assert client.put('/api/astra/demo-cues',json={'revision':old['revision'],'id':'intro','text':text}).status_code==400
    assert not demo_cues.DOCUMENT.exists()

def test_external_edit_reloaded_and_invalid_read_preserves_last_good(client):
    demo_cues.DOCUMENT.parent.mkdir(parents=True)
    demo_cues.DOCUMENT.write_text('## intro · 开场\n\n外部编辑。\n','utf-8')
    assert client.get('/api/astra/demo-cues').json()['entries'][0]['text']=='外部编辑。'
    demo_cues.DOCUMENT.write_text('invalid','utf-8')
    fallback=client.get('/api/astra/demo-cues').json()
    assert fallback['stale'] is True
    assert fallback['entries'][0]['text']=='外部编辑。'
    assert demo_cues.DOCUMENT.read_text('utf-8')=='invalid'
    assert client.put('/api/astra/demo-cues',json={'revision':fallback['revision'],'id':'intro','text':'禁止覆盖坏文件'}).status_code==503

def test_plain_markdown_headings_are_read_without_rewriting_manuscript(client):
    raw='\ufeff# 演讲稿\r\n\r\n## 【P1】\r\n\r\n开场原话。\r\n\r\n## intro · 系统演示\r\n\r\n原话不改。\r\n\r\n## 【P4】\r\n\r\n总结原话。\r\n'
    demo_cues.DOCUMENT.parent.mkdir(parents=True)
    demo_cues.DOCUMENT.write_bytes(raw.encode('utf-8'))
    data=client.get('/api/astra/demo-cues').json()
    assert [e['title'] for e in data['entries']]==['【P1】','系统演示','【P4】']
    assert [e['text'] for e in data['entries']]==['开场原话。','原话不改。','总结原话。']
    assert data['entries'][1]['id']=='intro'
    assert demo_cues.DOCUMENT.read_bytes()==raw.encode('utf-8')
    assert demo_cues.DOCUMENT.with_name('astra-demo-cues.last-valid.md').read_bytes()==raw.encode('utf-8')
    entry=data['entries'][2]
    updated=client.put('/api/astra/demo-cues',json={'revision':data['revision'],'id':entry['id'],'text':'仅用户明确编辑的段落。'}).json()
    assert updated['entries'][:2]==data['entries'][:2]
    assert demo_cues.DOCUMENT.read_bytes().startswith(raw.split('总结原话。')[0].encode('utf-8'))

def test_duplicate_plain_titles_have_stable_distinct_ids():
    first=demo_cues.parse('## 【P4】\n甲\n## 【P4】\n乙\n')
    second=demo_cues.parse('## 新插入\n丙\n## 【P4】\n甲\n## 【P4】\n乙\n')
    assert first==second[1:]
    assert len({e['id'] for e in first})==2
    with pytest.raises(ValueError):demo_cues.parse('## intro · 甲\n甲\n## intro · 乙\n乙\n')

def test_cache_is_shared_with_new_clients_and_recovers_after_repair(client):
    demo_cues.DOCUMENT.parent.mkdir(parents=True)
    demo_cues.DOCUMENT.write_text('## 【P4】\n总结原话。\n','utf-8')
    good=client.get('/api/astra/demo-cues').json()
    demo_cues.DOCUMENT.write_bytes(b'\xff\xfe\x00')
    app=FastAPI();app.include_router(demo_cues.router)
    fresh=TestClient(app)
    cached=fresh.get('/api/astra/demo-cues').json()
    assert cached['entries']==good['entries'] and cached['stale']
    assert demo_cues.DOCUMENT.read_bytes()==b'\xff\xfe\x00'
    demo_cues.DOCUMENT.write_text('## 【P4】\n修复后的原话。\n','utf-8')
    repaired=fresh.get('/api/astra/demo-cues').json()
    assert 'stale' not in repaired
    assert repaired['entries'][0]['text']=='修复后的原话。'

def test_no_cache_and_invalid_document_reports_error_without_fabricated_speech(client):
    demo_cues.DOCUMENT.parent.mkdir(parents=True)
    demo_cues.DOCUMENT.write_text('invalid','utf-8')
    assert client.get('/api/astra/demo-cues').status_code==503

def test_missing_manuscript_preserves_most_recent_saved_version(client):
    old=client.get('/api/astra/demo-cues').json()
    saved=client.put('/api/astra/demo-cues',json={
        'revision':old['revision'],'id':'intro','text':'最新开场提词。',
    }).json()
    demo_cues.DOCUMENT.rename(demo_cues.DOCUMENT.with_suffix('.editing'))

    fallback=client.get('/api/astra/demo-cues').json()
    assert fallback['stale'] is True
    assert fallback['entries']==saved['entries']
    assert fallback['revision']==saved['revision']
    assert not demo_cues.DOCUMENT.exists()


def test_reads_the_latest_markdown_and_edits_that_file(client):
    folder = demo_cues.PREFERRED_DIR
    folder.mkdir(parents=True)
    older = folder / '旧稿.md'
    newest = folder / '正式稿.MD'
    older.write_text('## intro · 开场\n旧稿。\n', 'utf-8')
    original = '## intro · 开场\n**重点**（现场提示）\n'
    newest.write_text(original, 'utf-8')
    os.utime(older, (1_700_000_000, 1_700_000_000))
    os.utime(newest, (1_700_000_001, 1_700_000_001))
    (folder / '备忘.txt').write_text('无关文件', 'utf-8')
    (folder / '子目录.md').mkdir()
    backup = demo_cues.DOCUMENT
    backup.parent.mkdir()
    backup.write_text('## intro · 开场\n备用稿。\n', 'utf-8')

    data = client.get('/api/astra/demo-cues').json()
    assert data['path'] == str(newest)
    assert data['entries'][0]['text'] == '**重点**（现场提示）'
    assert newest.read_text('utf-8') == original
    reply = client.put('/api/astra/demo-cues', json={
        'revision':data['revision'], 'id':'intro', 'text':'编辑后的正文。',
    })
    assert reply.status_code == 200
    assert reply.json()['path'] == str(newest)
    assert '编辑后的正文。' in newest.read_text('utf-8')
    assert '旧稿。' in older.read_text('utf-8')
    assert '备用稿。' in backup.read_text('utf-8')


def test_switching_files_with_identical_contents_rejects_an_old_editor_revision(client):
    folder = demo_cues.PREFERRED_DIR
    folder.mkdir(parents=True)
    first, second = folder / '一.md', folder / '二.md'
    content = '## intro · 开场\n相同内容。\n'
    first.write_text(content, 'utf-8')
    data = client.get('/api/astra/demo-cues').json()
    second.write_text(content, 'utf-8')
    os.utime(first, (1_700_000_000, 1_700_000_000))
    os.utime(second, (1_700_000_001, 1_700_000_001))
    reply = client.put('/api/astra/demo-cues', json={
        'revision':data['revision'], 'id':'intro', 'text':'陈旧窗口。',
    })
    assert reply.status_code == 409
    assert first.read_text('utf-8') == second.read_text('utf-8') == content


def test_unreadable_preferred_manuscript_uses_fallback_and_recovers(client):
    folder = demo_cues.PREFERRED_DIR
    folder.mkdir(parents=True)
    primary = folder / '演讲稿.md'
    primary.write_text('invalid', 'utf-8')
    backup = demo_cues.DOCUMENT
    backup.parent.mkdir()
    backup.write_text('## intro · 开场\n备用稿。\n', 'utf-8')
    fallback = client.get('/api/astra/demo-cues').json()
    assert fallback['stale'] and fallback['entries'][0]['text'] == '备用稿。'
    assert not demo_cues.last_valid_path().exists()

    primary.write_text('## intro · 开场\n目录里的稿。\n', 'utf-8')
    good = client.get('/api/astra/demo-cues').json()
    assert good['path'] == str(primary) and not good.get('stale')
    primary.write_text('invalid', 'utf-8')
    cached = client.get('/api/astra/demo-cues').json()
    assert cached['stale'] and cached['entries'] == good['entries']
    assert primary.read_text('utf-8') == 'invalid'
    assert client.put('/api/astra/demo-cues', json={
        'revision':cached['revision'], 'id':'intro', 'text':'不得覆盖。',
    }).status_code == 503


def test_default_preferred_dir_targets_current_prompter_folder():
    assert demo_cues.PREFERRED_DIR == demo_cues.PROJECT_ROOT / '06-汇报-演示-录屏-截图' / '03-【提词器】' / '【当前提词器】'


def test_parent_prompter_dir_files_are_ignored(client):
    parent = demo_cues.PREFERRED_DIR.parent
    parent.mkdir(parents=True, exist_ok=True)
    demo_cues.PREFERRED_DIR.mkdir(parents=True, exist_ok=True)
    parent_file = parent / '父目录新版.md'
    current_file = demo_cues.PREFERRED_DIR / '当前正式稿.md'
    parent_file.write_text('## intro · 开场\n父目录稿。\n', 'utf-8')
    current_file.write_text('## intro · 开场\n当前目录稿。\n', 'utf-8')
    os.utime(current_file, (1_700_000_000, 1_700_000_000))
    os.utime(parent_file, (1_700_000_010, 1_700_000_010))

    data = client.get('/api/astra/demo-cues').json()
    assert data['path'] == str(current_file)
    assert data['entries'][0]['text'] == '当前目录稿。'

    current_file.unlink()
    demo_cues.last_valid_path().unlink(missing_ok=True)
    demo_cues.DOCUMENT.parent.mkdir(parents=True, exist_ok=True)
    demo_cues.DOCUMENT.write_text('## intro · 开场\n备用稿。\n', 'utf-8')

    fallback = client.get('/api/astra/demo-cues').json()
    assert fallback['path'] == str(demo_cues.DOCUMENT)
    assert fallback['entries'][0]['text'] == '备用稿。'
