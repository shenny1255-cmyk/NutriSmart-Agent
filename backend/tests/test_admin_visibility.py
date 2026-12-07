"""Admin ẩn câu AI gốc, người dùng nhận đính chính; Expert không tự kiểm duyệt."""
from fastapi.testclient import TestClient
from app.main import app
from test_chat_flags import ctx


def test_admin_an_cau_ai_goc_nhung_giu_noi_dung_kiem_toan(ctx):
    client = TestClient(app)
    hu = {'Authorization': f"Bearer {ctx['tok1']}"}
    ha = {'Authorization': f"Bearer {ctx['tok_exp']}"}
    flagged = client.post(f"/api/v1/chat/messages/{ctx['a_msg'].id}/flag", headers=hu, json={'reason': 'INACCURATE'})
    assert flagged.status_code == 201, flagged.text
    path = f"/api/v1/expert/chat-flags/{flagged.json()['id']}/resolve"
    response = client.patch(path, headers=ha, json={
        'action': 'RESOLVE', 'expert_reply': 'Tránh thực phẩm chứa dị nguyên đã biết.',
        'add_to_rag': False, 'hide_ai_answer': True})
    assert response.status_code == 200, response.text
    messages = client.get('/api/v1/chat/messages', headers=hu).json()
    answer = next(row for row in messages if row['id'] == ctx['a_msg'].id)
    assert 'đã được Admin ẩn' in answer['content']
    assert answer['flag']['hide_ai_answer'] is True
    assert answer['flag']['expert_reply'] == 'Tránh thực phẩm chứa dị nguyên đã biết.'
    queue = client.get('/api/v1/expert/chat-flags?status=RESOLVED', headers=ha).json()
    assert next(row for row in queue if row['id'] == flagged.json()['id'])['ai_answer'] == ctx['a_msg'].content


def test_expert_khong_duoc_quyet_dinh_hien_an(ctx):
    db = ctx['db']
    ctx['exp'].role = 'EXPERT'
    db.commit()
    response = TestClient(app).patch(f"/api/v1/expert/chat-flags/{ctx['u1'].id}/resolve",
            headers={'Authorization': f"Bearer {ctx['tok_exp']}"}, json={'action': 'DISMISS'})
    assert response.status_code == 403
