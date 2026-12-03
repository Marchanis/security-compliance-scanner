from unittest.mock import patch, MagicMock
from check_iam import check_iam_mfa
import json
from datetime import datetime
from botocore.exceptions import ClientError

def test_detects_users_without_mfa():
    fake_iam = MagicMock()

    fake_iam.get_paginator.return_value.paginate.return_value = [{
        'Users': [
            {
                'UserName': 'sol',
                'UserId': '123',
                'Arn': 'arn:aws:iam::123:user/sol',
                'CreateDate': '2024-01-01'
            },
            {
                'UserName': 'bob',
                'UserId': '456',
                'Arn': 'arn:aws:iam::123:user/bob',
                'CreateDate': '2024-01-01'
            }
        ]
    }]

    def fake_mfa(UserName):
        if UserName == 'sol':
            return {'MFADevices': []}

        return {'MFADevices': [{'SerialNumber': 'mfa-device-123'}]}

    fake_iam.list_mfa_devices.side_effect = fake_mfa

    with patch('check_iam.boto3.client', return_value=fake_iam):
        result = check_iam_mfa()

    assert len(result['NO_MFA_Users']) == 1
    assert result['NO_MFA_Users'][0]['UserName'] == 'sol'
    


def test_checks_users_on_every_page():
    fake_iam = MagicMock()

    fake_iam.get_paginator.return_value.paginate.return_value = [
        {
            'Users': [
                {
                    'UserName': 'sol',
                    'UserId': '123',
                    'Arn': 'arn:aws:iam::123:user/sol',
                    'CreateDate': '2024-01-01'
                }
            ]
        },
        {
            'Users': [
                {
                    'UserName': 'bob',
                    'UserId': '456',
                    'Arn': 'arn:aws:iam::123:user/bob',
                    'CreateDate': '2024-01-01'
                }
            ]
        }
    ]

    fake_iam.list_mfa_devices.return_value = {'MFADevices': []}

    with patch('check_iam.boto3.client', return_value=fake_iam):
        result = check_iam_mfa()

    assert len(result['NO_MFA_Users']) == 2
    assert result['NO_MFA_Users'][0]['UserName'] == 'sol'
    assert result['NO_MFA_Users'][1]['UserName'] == 'bob'
    
def test_result_can_be_converted_to_json():
    fake_iam = MagicMock()

    fake_iam.get_paginator.return_value.paginate.return_value = [{
        'Users': [
            {
                'UserName': 'sol',
                'UserId': '123',
                'Arn': 'arn:aws:iam::123:user/sol',
                'CreateDate': datetime(2024, 1, 1)
            }
        ]
    }]

    fake_iam.list_mfa_devices.return_value = {'MFADevices': []}

    with patch('check_iam.boto3.client', return_value=fake_iam):
        result = check_iam_mfa()

    json.dumps(result)

def test_skips_users_without_console_login_profile():
    fake_iam = MagicMock()

    fake_iam.get_paginator.return_value.paginate.return_value = [{
        'Users': [
            {
                'UserName': 'bob',
                'UserId': '456',
                'Arn': 'arn:aws:iam::123:user/bob',
                'CreateDate': '2024-01-01'
            }
        ]
    }]

    fake_iam.get_login_profile.side_effect = ClientError(
        {'Error': {'Code': 'NoSuchEntity', 'Message': 'Login profile not found'}},
        'GetLoginProfile'
    )

    with patch('check_iam.boto3.client', return_value=fake_iam):
        result = check_iam_mfa()

    assert result['NO_MFA_Users'] == []
    assert result['errors'] == []
    fake_iam.list_mfa_devices.assert_not_called()