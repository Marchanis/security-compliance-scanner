from unittest.mock import patch, MagicMock
from check_ec2 import check_ec2_sg


def test_detects_public_ssh_access():
    fake_ec2 = MagicMock()

    fake_ec2.get_paginator.return_value.paginate.return_value = [{
        'SecurityGroups': [
            {
                'GroupId': 'sg-123',
                'GroupName': 'public-ssh',
                'IpPermissions': [
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 22,
                        'ToPort': 22,
                        'IpRanges': [
                            {'CidrIp': '0.0.0.0/0'}
                        ]
                    }
                ]
            }
        ]
    }]

    with patch('check_ec2.boto3.client', return_value=fake_ec2):
        result = check_ec2_sg()

    assert len(result['Security_Group']) == 1
    assert result['Security_Group'][0]['GroupId'] == 'sg-123'
    assert result['Security_Group'][0]['FromPort'] == 22
    assert result['All_Traffic'] == []
    
    
def test_detects_all_traffic_open_to_internet():
    fake_ec2 = MagicMock()

    fake_ec2.get_paginator.return_value.paginate.return_value = [{
        'SecurityGroups': [
            {
                'GroupId': 'sg-456',
                'GroupName': 'allow-all',
                'IpPermissions': [
                    {
                        'IpProtocol': '-1',
                        'IpRanges': [
                            {'CidrIp': '0.0.0.0/0'}
                        ]
                    }
                ]
            }
        ]
    }]

    with patch('check_ec2.boto3.client', return_value=fake_ec2):
        result = check_ec2_sg()

    assert len(result['All_Traffic']) == 1
    assert result['All_Traffic'][0]['GroupId'] == 'sg-456'
    assert result['All_Traffic'][0]['CidrIp'] == '0.0.0.0/0'
    assert result['Security_Group'] == []
    
    
    
    

def test_detects_public_rdp_access():
    fake_ec2 = MagicMock()

    fake_ec2.get_paginator.return_value.paginate.return_value = [{
        'SecurityGroups': [
            {
                'GroupId': 'sg-789',
                'GroupName': 'public-rdp',
                'IpPermissions': [
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 3389,
                        'ToPort': 3389,
                        'IpRanges': [
                            {'CidrIp': '0.0.0.0/0'}
                        ]
                    }
                ]
            }
        ]
    }]

    with patch('check_ec2.boto3.client', return_value=fake_ec2):
        result = check_ec2_sg()

    assert len(result['Security_Group']) == 1
    assert result['Security_Group'][0]['GroupId'] == 'sg-789'
    assert result['Security_Group'][0]['FromPort'] == 3389
    assert result['All_Traffic'] == []
    



def test_detects_public_rdp_access_ipv6():
    fake_ec2 = MagicMock()

    fake_ec2.get_paginator.return_value.paginate.return_value = [{
        'SecurityGroups': [
            {
                'GroupId': 'sg-ipv6',
                'GroupName': 'public-rdp-ipv6',
                'IpPermissions': [
                    {
                        'IpProtocol': 'tcp',
                        'FromPort': 3389,
                        'ToPort': 3389,
                        'IpRanges': [],
                        'Ipv6Ranges': [
                            {'CidrIpv6': '::/0'}
                        ]
                    }
                ]
            }
        ]
    }]

    with patch('check_ec2.boto3.client', return_value=fake_ec2):
        result = check_ec2_sg()

    assert len(result['Security_Group']) == 1
    assert result['Security_Group'][0]['GroupId'] == 'sg-ipv6'
    assert result['Security_Group'][0]['CidrIpv6'] == '::/0'
    
def test_checks_security_groups_across_multiple_pages():
    fake_ec2 = MagicMock()

    fake_ec2.get_paginator.return_value.paginate.return_value = [
        {
            'SecurityGroups': [
                {
                    'GroupId': 'sg-private',
                    'GroupName': 'private-group',
                    'IpPermissions': []
                }
            ]
        },
        {
            'SecurityGroups': [
                {
                    'GroupId': 'sg-public',
                    'GroupName': 'public-ssh',
                    'IpPermissions': [
                        {
                            'IpProtocol': 'tcp',
                            'FromPort': 22,
                            'ToPort': 22,
                            'IpRanges': [
                                {'CidrIp': '0.0.0.0/0'}
                            ]
                        }
                    ]
                }
            ]
        }
    ]

    with patch('check_ec2.boto3.client', return_value=fake_ec2):
        result = check_ec2_sg()

    assert len(result['Security_Group']) == 1
    assert result['Security_Group'][0]['GroupId'] == 'sg-public'

    fake_ec2.get_paginator.assert_called_once_with(
        'describe_security_groups'
    )

def test_check_ec2_uses_requested_region():
    fake_ec2 = MagicMock()
    fake_ec2.get_paginator.return_value.paginate.return_value = [
        {"SecurityGroups": []}
    ]

    with patch("check_ec2.boto3.client", return_value=fake_ec2) as mock_client:
        check_ec2_sg(region_name="eu-west-1")

    mock_client.assert_called_once_with(
        "ec2",
        region_name="eu-west-1"
    )