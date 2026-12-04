from unittest.mock import patch, MagicMock
from check_s3 import check_public_buckets
from botocore.exceptions import ClientError
import json
from datetime import datetime, timezone


def test_flags_only_public_bucket():
    fake_s3 = MagicMock()
    fake_paginator = MagicMock()
    fake_paginator.paginate.return_value = [
        {
            'Buckets': [
                {'Name': 'bucket-one', 'CreationDate': '2024-01-01'},
                {'Name': 'bucket-two', 'CreationDate': '2024-01-01'},
            ]
        }
    ]

    fake_s3.get_paginator.return_value = fake_paginator

    def fake_status(Bucket):
        return {'PolicyStatus': {'IsPublic': Bucket == 'bucket-one'}}

    fake_s3.get_bucket_policy_status.side_effect = fake_status

    with patch('check_s3.boto3.client', return_value=fake_s3):
        result = check_public_buckets()


    assert result == {'Public_bucket':  [{'Name': 'bucket-one', 'CreationDate': '2024-01-01', 'BucketArn': 'arn:aws:s3:::bucket-one'}],
                      'Public_bucket_ACL': [],
                      'Public_access_block': [],
                      'errors': []}

    assert len(result['Public_bucket']) == 1

def test_list_buckets_error():
    fake_s3 = MagicMock()
    fake_paginator = MagicMock()

    fake_paginator.paginate.side_effect = ClientError(
        {
            'Error': {
                'Code': 'AccessDenied',
                'Message': 'Access denied'
            }
        },
        'ListBuckets'
    )

    fake_s3.get_paginator.return_value = fake_paginator

    with patch('check_s3.boto3.client', return_value=fake_s3):
        result = check_public_buckets()

    assert result['Public_bucket'] == []
    assert 'errors' in result
    assert 'AccessDenied' in result['errors'][0]

def test_bucket_policy_error():
    fake_s3 = MagicMock()
    fake_paginator = MagicMock()

    fake_paginator.paginate.return_value = [
        {
            'Buckets': [
                {'Name': 'bucket-one', 'CreationDate': '2024-01-01'},
                {'Name': 'bucket-two', 'CreationDate': '2024-01-01'}
            ]
        }
    ]

    fake_s3.get_paginator.return_value = fake_paginator

    def fake_status(Bucket):
        if Bucket == 'bucket-two':
            raise ClientError(
                {
                    'Error': {
                        'Code': 'AccessDenied',
                        'Message': 'Access denied'
                    }
                },
                'GetBucketPolicyStatus'
            )

        return {'PolicyStatus': {'IsPublic': True}}

    fake_s3.get_bucket_policy_status.side_effect = fake_status

    with patch('check_s3.boto3.client', return_value=fake_s3):
        result = check_public_buckets()

    assert len(result['Public_bucket']) == 1
    assert result['Public_bucket'][0]['Name'] == 'bucket-one'
    assert len(result['errors']) == 1
    assert 'AccessDenied' in result['errors'][0]

def test_checks_buckets_across_multiple_pages():
    fake_s3 = MagicMock()
    fake_paginator = MagicMock()

    fake_paginator.paginate.return_value = [
        {
            'Buckets': [
                {'Name': 'bucket-one', 'CreationDate': '2024-01-01'}
            ]
        },
        {
            'Buckets': [
                {'Name': 'bucket-two', 'CreationDate': '2024-01-02'}
            ]
        }
    ]

    fake_s3.get_paginator.return_value = fake_paginator

    fake_s3.get_bucket_policy_status.return_value = {
        'PolicyStatus': {'IsPublic': True}
    }

    with patch('check_s3.boto3.client', return_value=fake_s3):
        result = check_public_buckets()

    assert len(result['Public_bucket']) == 2

    bucket_names = [
        bucket['Name'] for bucket in result['Public_bucket']
    ]

    assert bucket_names == ['bucket-one', 'bucket-two']
    assert fake_s3.get_bucket_policy_status.call_count == 2
    assert result['errors'] == []

def test_detects_public_bucket_acl():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = mock_client.return_value

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'public-acl-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {
            'Grants': [{
                'Grantee': {
                    'Type': 'Group',
                    'URI': 'http://acs.amazonaws.com/groups/global/AllUsers'
                },
                'Permission': 'READ'
            }]
        }

        result = check_public_buckets()

        assert len(result['Public_bucket_ACL']) == 1
        assert result['Public_bucket_ACL'][0]['Name'] == 'public-acl-bucket'
        assert result['Public_bucket_ACL'][0]['Permission'] == 'READ'
        assert result['errors'] == []
        
def test_detects_authenticated_users_acl():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = mock_client.return_value

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'authenticated-acl-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {
            'Grants': [{
                'Grantee': {
                    'Type': 'Group',
                    'URI': 'http://acs.amazonaws.com/groups/global/AuthenticatedUsers'
                },
                'Permission': 'READ'
            }]
        }

        result = check_public_buckets()

        assert len(result['Public_bucket_ACL']) == 1
        assert result['Public_bucket_ACL'][0]['Name'] == 'authenticated-acl-bucket'
        assert result['Public_bucket_ACL'][0]['Permission'] == 'READ'
        assert result['Public_bucket_ACL'][0]['Grantee'] == (
            'http://acs.amazonaws.com/groups/global/AuthenticatedUsers'
        )
        assert result['errors'] == []
        
def test_ignores_private_bucket_acl():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = mock_client.return_value

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'private-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {
            'Grants': [{
                'Grantee': {
                    'Type': 'CanonicalUser',
                    'ID': 'owner-canonical-id'
                },
                'Permission': 'FULL_CONTROL'
            }]
        }

        result = check_public_buckets()

        assert result['Public_bucket_ACL'] == []
        assert result['errors'] == []
    
def test_acl_error_does_not_stop_scanning_other_buckets():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = mock_client.return_value

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [
                {'Name': 'bucket-one', 'CreationDate': '2026-01-01'},
                {'Name': 'bucket-two', 'CreationDate': '2026-01-02'}
            ]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        def fake_acl(Bucket):
            if Bucket == 'bucket-one':
                raise ClientError(
                    {
                        'Error': {
                            'Code': 'AccessDenied',
                            'Message': 'Access denied'
                        }
                    },
                    'GetBucketAcl'
                )

            return {
                'Grants': [{
                    'Grantee': {
                        'Type': 'Group',
                        'URI': 'http://acs.amazonaws.com/groups/global/AllUsers'
                    },
                    'Permission': 'READ'
                }]
            }

        s3_mock.get_bucket_acl.side_effect = fake_acl

        result = check_public_buckets()

        assert len(result['errors']) == 1
        assert 'AccessDenied' in result['errors'][0]

        assert len(result['Public_bucket_ACL']) == 1
        assert result['Public_bucket_ACL'][0]['Name'] == 'bucket-two'

def test_ignores_bucket_with_all_block_public_access_settings_enabled():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = mock_client.return_value

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'protected-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {'Grants': []}

        s3_mock.get_public_access_block.return_value = {
            'PublicAccessBlockConfiguration': {
                'BlockPublicAcls': True,
                'IgnorePublicAcls': True,
                'BlockPublicPolicy': True,
                'RestrictPublicBuckets': True
            }
        }

        result = check_public_buckets()

        assert result['Public_access_block'] == []
        assert result['errors'] == []
def test_detects_disabled_block_public_access_setting():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = MagicMock()
        sts_mock = MagicMock()
        s3control_mock = MagicMock()

        def client_factory(service, **kwargs):
            if service == 's3':
                return s3_mock
            if service == 'sts':
                return sts_mock
            if service == 's3control':
                return s3control_mock

        mock_client.side_effect = client_factory

        sts_mock.get_caller_identity.return_value = {
            'Account': '123456789012'
        }

        s3control_mock.get_public_access_block.side_effect = ClientError(
            {
                'Error': {
                    'Code': 'NoSuchPublicAccessBlockConfiguration',
                    'Message': 'Not configured'
                }
            },
            'GetPublicAccessBlock'
        )

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'incomplete-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {'Grants': []}

        s3_mock.get_public_access_block.return_value = {
            'PublicAccessBlockConfiguration': {
                'BlockPublicAcls': True,
                'IgnorePublicAcls': True,
                'BlockPublicPolicy': False,
                'RestrictPublicBuckets': True
            }
        }

        result = check_public_buckets()

        assert len(result['Public_access_block']) == 1
        assert result['Public_access_block'][0]['Name'] == 'incomplete-bucket'
        assert result['Public_access_block'][0]['MissingSettings'] == [
            'BlockPublicPolicy'
        ]
        assert result['errors'] == []

def test_detects_missing_block_public_access_configuration():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = mock_client.return_value

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'unconfigured-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {'Grants': []}

        s3_mock.get_public_access_block.side_effect = ClientError(
            {
                'Error': {
                    'Code': 'NoSuchPublicAccessBlockConfiguration',
                    'Message': 'Configuration not found'
                }
            },
            'GetPublicAccessBlock'
        )

        result = check_public_buckets()

        assert len(result['Public_access_block']) == 1
        assert result['Public_access_block'][0]['Name'] == 'unconfigured-bucket'
        assert result['Public_access_block'][0]['Status'] == 'NotConfigured'
        assert result['errors'] == []

def test_block_public_access_error_is_recorded():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = MagicMock()
        sts_mock = MagicMock()
        s3control_mock = MagicMock()

        def client_factory(service, **kwargs):
            if service == 's3':
                return s3_mock
            if service == 'sts':
                return sts_mock
            if service == 's3control':
                return s3control_mock

        mock_client.side_effect = client_factory

        sts_mock.get_caller_identity.return_value = {
            'Account': '123456789012'
        }

        s3control_mock.get_public_access_block.side_effect = ClientError(
            {
                'Error': {
                    'Code': 'NoSuchPublicAccessBlockConfiguration',
                    'Message': 'Not configured'
                }
            },
            'GetPublicAccessBlock'
        )

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'restricted-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {'Grants': []}

        s3_mock.get_public_access_block.side_effect = ClientError(
            {
                'Error': {
                    'Code': 'AccessDenied',
                    'Message': 'Access denied'
                }
            },
            'GetPublicAccessBlock'
        )

        result = check_public_buckets()

        assert result['Public_access_block'] == []
        assert len(result['errors']) == 1
        assert 'AccessDenied' in result['errors'][0]


@patch('check_s3.boto3.client')
def test_s3_creation_date_is_json_serializable(mock_boto_client):
    mock_s3 = MagicMock()
    mock_boto_client.return_value = mock_s3

    creation_date = datetime(2026, 12, 3, tzinfo=timezone.utc)

    mock_s3.get_paginator.return_value.paginate.return_value = [
        {
            'Buckets': [
                {
                    'Name': 'public-test-bucket',
                    'CreationDate': creation_date
                }
            ]
        }
    ]

    mock_s3.get_bucket_policy_status.return_value = {
        'PolicyStatus': {'IsPublic': True}
    }

    mock_s3.get_bucket_acl.return_value = {'Grants': []}

    mock_s3.get_public_access_block.return_value = {
        'PublicAccessBlockConfiguration': {
            'BlockPublicAcls': True,
            'IgnorePublicAcls': True,
            'BlockPublicPolicy': True,
            'RestrictPublicBuckets': True
        }
    }

    result = check_public_buckets()

    serialized_result = json.dumps(result)

    assert isinstance(
        result['Public_bucket'][0]['CreationDate'],
        str
    )
    assert 'public-test-bucket' in serialized_result

def test_account_level_bpa_prevents_false_bucket_finding():
    with patch('check_s3.boto3.client') as mock_client:
        s3_mock = MagicMock()
        sts_mock = MagicMock()
        s3control_mock = MagicMock()

        def client_factory(service, **kwargs):
            if service == 's3':
                return s3_mock
            if service == 'sts':
                return sts_mock
            if service == 's3control':
                return s3control_mock

        mock_client.side_effect = client_factory

        sts_mock.get_caller_identity.return_value = {
            'Account': '123456789012'
        }

        s3control_mock.get_public_access_block.return_value = {
            'PublicAccessBlockConfiguration': {
                'BlockPublicAcls': True,
                'IgnorePublicAcls': True,
                'BlockPublicPolicy': True,
                'RestrictPublicBuckets': True
            }
        }

        paginator = MagicMock()
        paginator.paginate.return_value = [{
            'Buckets': [{
                'Name': 'account-protected-bucket',
                'CreationDate': '2026-01-01'
            }]
        }]
        s3_mock.get_paginator.return_value = paginator

        s3_mock.get_bucket_policy_status.side_effect = ClientError(
            {'Error': {'Code': 'NoSuchBucketPolicy'}},
            'GetBucketPolicyStatus'
        )

        s3_mock.get_bucket_acl.return_value = {'Grants': []}

        s3_mock.get_public_access_block.side_effect = ClientError(
            {
                'Error': {
                    'Code': 'NoSuchPublicAccessBlockConfiguration',
                    'Message': 'Configuration not found'
                }
            },
            'GetPublicAccessBlock'
        )

        result = check_public_buckets()

        assert result['Public_access_block'] == []
        assert result['errors'] == []