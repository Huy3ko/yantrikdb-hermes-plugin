"""Cross-contract regression tests for local integration and fork namespace."""
from types import SimpleNamespace
from unittest.mock import MagicMock
import sys

def _client(plugin):
    embedded = sys.modules[plugin[0].__name__ + '.embedded']
    c = embedded.EmbeddedYantrikDBClient.__new__(embedded.EmbeddedYantrikDBClient)
    c.config = SimpleNamespace(top_k=5, skill_namespace='private:skills')
    c._skill_ns = 'private:skills'
    c._db = MagicMock()
    c._db.reify_supersedes_links.return_value = 0
    c._db.recall.return_value = []
    return c

def test_reify_enumerates_only_configured_skill_namespace(plugin):
    c = _client(plugin)
    c.skill_reify_revisions()
    assert len(c._db.recall.call_args_list) == 2
    assert all(call.kwargs['namespace'] == 'private:skills' for call in c._db.recall.call_args_list)

def test_reify_does_not_run_unscoped_engine_sweep(plugin):
    c = _client(plugin)
    c._db.reify_supersedes_links.side_effect = RuntimeError('foreign namespace')
    c.skill_reify_revisions('example.skill')
    c._db.reify_supersedes_links.assert_not_called()

def test_reify_does_not_guess_link_for_unmarked_records(plugin):
    c = _client(plugin)
    c._skill_versions = MagicMock(return_value=[
        {'rid':'new','metadata':{'skill_id':'example.skill'},'current_status':'active'},
        {'rid':'old','metadata':{'skill_id':'example.skill'},'current_status':'active'},
    ])
    c._db.linked_records.return_value = []
    r=c.skill_reify_revisions('example.skill')
    c._db.link.assert_not_called()
    assert r.get('links_created') == 0
    assert r.get('ambiguous'), r

def test_reify_does_not_infer_marked_revision_order(plugin):
    c = _client(plugin)
    c._skill_versions = MagicMock(return_value=[
        {'rid':'new','metadata':{'skill_id':'example.skill','supersedes_skill_id':'example.skill'}},
        {'rid':'old','metadata':{'skill_id':'example.skill'}},
    ])
    c._db.linked_records.return_value = []
    r = c.skill_reify_revisions('example.skill')
    c._db.link.assert_not_called()
    assert r.get('ambiguous') == ['example.skill']

def test_reify_migrates_explicit_rid_pointer_within_scope(plugin):
    c = _client(plugin)
    c._skill_versions = MagicMock(return_value=[
        {'rid':'new','namespace':'private:skills','metadata':{'skill_id':'example.skill','supersedes':'old'}},
        {'rid':'old','namespace':'private:skills','metadata':{'skill_id':'example.skill'}},
    ])
    c._db.linked_records.return_value = []
    r = c.skill_reify_revisions('example.skill')
    c._db.link.assert_called_once_with('new','old','supersedes')
    assert r.get('links_created') == 1 and r.get('ok') is True

def test_reify_refuses_pointer_to_foreign_record(plugin):
    c = _client(plugin)
    c._skill_versions = MagicMock(return_value=[
        {'rid':'new','namespace':'private:skills','metadata':{'skill_id':'example.skill','supersedes':'foreign'}},
        {'rid':'old','namespace':'private:skills','metadata':{'skill_id':'example.skill'}},
    ])
    c._db.linked_records.return_value = []
    r = c.skill_reify_revisions('example.skill')
    c._db.link.assert_not_called()
    assert r.get('ambiguous') == ['example.skill']

def test_reify_does_not_hide_link_lookup_errors(plugin):
    c = _client(plugin)
    c._skill_versions = MagicMock(return_value=[
        {'rid':'new','metadata':{'skill_id':'example.skill','supersedes_skill_id':'example.skill'}},
        {'rid':'old','metadata':{'skill_id':'example.skill'}},
    ])
    c._db.linked_records.side_effect = RuntimeError('lookup failed')
    import pytest
    with pytest.raises(Exception, match='lookup failed'):
        c.skill_reify_revisions('example.skill')
    c._db.link.assert_not_called()
