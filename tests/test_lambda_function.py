from unittest.mock import patch, MagicMock
from lambda_function import lambda_handler


def test_lambda_handler_runs_checks_and_publishes_sns():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'}):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {'Security_Group': [], 'All_Traffic': [] , 'errors': []}
        s3_mock.return_value = {
            'Public_bucket': [{'Name': 'test-bucket', 'CreationDate': '2024-01-01', 'BucketArn': 'arn:aws:s3:::test-bucket'}],'Public_bucket_ACL': [],
            'Public_access_block': [],
            'errors': []
        }
        rds_mock.return_value = {'RDS_unencrypted': [], 'Publicly_Accesible': [], 'errors': []}

        fake_sns = MagicMock()
        boto_mock.return_value = fake_sns

        result = lambda_handler({}, None)

        assert 'checking_iam' in result
        assert 'checking_ec2' in result
        assert 'checking_s3' in result
        assert 'checking_rds' in result

        iam_mock.assert_called_once()
        ec2_mock.assert_called_once()
        s3_mock.assert_called_once()
        rds_mock.assert_called_once()

        fake_sns.publish.assert_called_once()

def test_lambda_handler_continues_when_s3_check_crashes():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'}):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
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

        # S3 failure must be recorded.
        assert result['checking_s3']['errors'] == [
            "Unexpected S3 failure"
        ]

        # RDS must still execute.
        rds_mock.assert_called_once()

        # The scanner must notify us about the error.
        fake_sns.publish.assert_called_once()

        message = fake_sns.publish.call_args.kwargs['Message']
        assert "Unexpected S3 failure" in message

def test_lambda_handler_sends_sns_for_s3_acl_finding():

    with patch('lambda_function.check_iam.check_iam_mfa') as iam_mock, \
         patch('lambda_function.check_ec2.check_ec2_sg') as ec2_mock, \
         patch('lambda_function.check_s3.check_public_buckets') as s3_mock, \
         patch('lambda_function.check_rds.check_rds_encryption') as rds_mock, \
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
            'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}

        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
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
         patch('lambda_function.boto3.client') as boto_mock, \
         patch.dict('os.environ', {
             'SNS_TOPIC_ARN': 'arn:aws:sns:us-east-1:123:security-alerts'
         }):

        iam_mock.return_value = {'NO_MFA_Users': [], 'errors': []}
        ec2_mock.return_value = {
            'Security_Group': [],
            'All_Traffic': [],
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