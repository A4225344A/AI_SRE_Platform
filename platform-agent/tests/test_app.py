from unittest.mock import patch


def test_health_and_alert_authentication():
    from agent.app import app
    client = app.test_client()
    assert client.get('/healthz').status_code == 200
    with patch('agent.app.enqueue') as enqueue:
        assert client.post('/alert', json={'alerts': []}).status_code == 401
        response = client.post('/alert', json={'alerts': []},
                               headers={'Authorization': 'Bearer dummy-alert-token'})
        assert response.status_code == 200
        assert response.get_json() == {'accepted': 0}
        enqueue.assert_not_called()


def test_package_import_does_not_start_runtime():
    import subprocess
    import sys
    from pathlib import Path
    result = subprocess.run([sys.executable, '-c',
        'import agent, sys; assert "agent.clients" not in sys.modules; assert "agent.app" not in sys.modules'],
        cwd=Path(__file__).parents[1] / 'src', capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
