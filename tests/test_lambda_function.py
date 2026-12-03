from unittest.mock import patch, MagicMock
from lambda_function import lambda_handler, run_regional_checks
import json


def test_lambda_handler_runs_checks_and_publishes_sns():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.region_utils.get_enabled_regions',
               return_value=['us-east-1']) as regions_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
             'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
            'Wide_Port_Range': [],
            'errors': []
        }
        s3_mock.return_value = {
            'Public_bucket': [{
                'Name': 'test-bucket',
                'CreationDate': '2024-01-01',
                'BucketArn': 'arn:aws:s3:::test-bucket'
            }],
            'Public_bucket_ACL': [],
            'Public_access_block': [],
            'errors': []
        }
        rds_mock.return_value = {
            'RDS_unencrypted': [],
            'Publicly_Accesible': [],
            'errors': []
        }

        fake_sns = MagicMock()
        boto_mock.return_value = fake_sns

        result = lambda_handler({}, None)

        assert 'checking_iam' in result
        assert 'checking_ec2' in result
        assert 'checking_s3' in result
        assert 'checking_rds' in result

        iam_mock.assert_called_once()
        ec2_mock.assert_called_once_with(region_name='us-east-1')
        s3_mock.assert_called_once()
        rds_mock.assert_called_once_with(region_name='us-east-1')
        regions_mock.assert_called_once()

        fake_sns.publish.assert_called_once()
        message = fake_sns.publish.call_args.kwargs['Message']
        parsed = json.loads(message)
        assert parsed['findings']['S3_Public_Policy'][0]['Name'] == 'test-bucket'


def test_lambda_handler_continues_when_s3_check_crashes():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.region_utils.get_enabled_regions',
               return_value=['us-east-1']) as regions_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
             'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
            'Wide_Port_Range': [],
            'errors': []
        }

        s3_mock.side_effect = RuntimeError("Unexpected S3 failure")

        rds_mock.return_value = {
            'RDS_unencrypted': [],
            'Publicly_Accesible': [],
            'errors': []
        }

        fake_sns = MagicMock()
        boto_mock.return_value = fake_sns

        result = lambda_handler({}, None)

        assert result['checking_s3']['errors'] == [
            "Unexpected S3 failure"
        ]

        rds_mock.assert_called_once_with(region_name='us-east-1')

        fake_sns.publish.assert_called_once()

        message = fake_sns.publish.call_args.kwargs['Message']
        assert "Unexpected S3 failure" in message


def test_lambda_handler_sends_sns_for_s3_acl_finding():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.region_utils.get_enabled_regions',
               return_value=['us-east-1']) as regions_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
             'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
            'Wide_Port_Range': [],
            'errors': []
        }
        s3_mock.return_value = {
            'Public_bucket': [],
            'Public_bucket_ACL': [{'Bucket': 'test-bucket'}],
            'Public_access_block': [],
            'errors': []
        }
        rds_mock.return_value = {
            'RDS_unencrypted': [],
            'Publicly_Accesible': [],
            'errors': []
        }

        sns_mock = boto_mock.return_value
        lambda_handler({}, None)

        sns_mock.publish.assert_called_once()


def test_lambda_handler_sends_sns_for_s3_block_public_access_finding():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.region_utils.get_enabled_regions',
               return_value=['us-east-1']) as regions_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
             'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
            'Wide_Port_Range': [],
            'errors': []
        }
        s3_mock.return_value = {
            'Public_bucket': [],
            'Public_bucket_ACL': [],
            'Public_access_block': [{'Bucket': 'test-bucket'}],
            'errors': []
        }
        rds_mock.return_value = {
            'RDS_unencrypted': [],
            'Publicly_Accesible': [],
            'errors': []
        }

        sns_mock = boto_mock.return_value
        lambda_handler({}, None)

        sns_mock.publish.assert_called_once()


def test_run_regional_checks_aggregates_findings_with_region():

    def fake_check(region_name=None):
        return {
            "Security_Group": [
                {"GroupName": f"public-ssh-{region_name}"}
            ],
            "All_Traffic": [],
            "errors": []
        }

    result = run_regional_checks(
        "EC2",
        fake_check,
        ["eu-west-1", "us-east-1"],
        {
            "Security_Group": [],
            "All_Traffic": [],
            "errors": []
        }
    )

    assert len(result["Security_Group"]) == 2
    assert result["Security_Group"][0]["Region"] == "eu-west-1"
    assert result["Security_Group"][1]["Region"] == "us-east-1"
    assert result["errors"] == []


def test_run_regional_checks_continues_after_region_failure():

    def fake_check(region_name=None):
        if region_name == "eu-west-1":
            raise RuntimeError("Access denied")

        return {
            "Security_Group": [
                {"GroupName": "public-ssh"}
            ],
            "All_Traffic": [],
            "errors": []
        }

    result = run_regional_checks(
        "EC2",
        fake_check,
        ["eu-west-1", "us-east-1"],
        {
            "Security_Group": [],
            "All_Traffic": [],
            "errors": []
        }
    )

    assert result["errors"] == [
        "eu-west-1: Access denied"
    ]

    assert len(result["Security_Group"]) == 1
    assert result["Security_Group"][0]["Region"] == "us-east-1"


def test_lambda_handler_sends_sns_for_ec2_wide_port_range_finding():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.region_utils.get_enabled_regions',
               return_value=['us-east-1']), \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
             'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {
            'NO_MFA_Users': [],
            'errors': []
        }

        ec2_mock.return_value = {
            'Security_Group': [{
                'GroupId': 'sg-risky-test',
                'GroupName': 'public-mysql',
                'FromPort': 3306,
                'CidrIp': '0.0.0.0/0'
            }],
            'All_Traffic': [],
            'Wide_Port_Range': [{
                'GroupId': 'sg-wide-test',
                'GroupName': 'wide-port-test',
                'FromPort': 10000,
                'ToPort': 12000,
                'Protocol': 'tcp',
                'CidrIp': '0.0.0.0/0'
            }],
            'errors': []
        }

        s3_mock.return_value = {
            'Public_bucket': [],
            'Public_bucket_ACL': [],
            'Public_access_block': [],
            'errors': []
        }

        rds_mock.return_value = {
            'RDS_unencrypted': [],
            'Publicly_Accesible': [],
            'errors': []
        }

        sns_mock = boto_mock.return_value

        lambda_handler({}, None)

        sns_mock.publish.assert_called_once()

        message = sns_mock.publish.call_args.kwargs['Message']
        parsed = json.loads(message)

        assert parsed['findings']['EC2_Wide_Port_Range'][0]['GroupId'] == 'sg-wide-test'
        assert parsed['findings']['EC2_Risky_Ports'][0]['GroupId'] == 'sg-risky-test'