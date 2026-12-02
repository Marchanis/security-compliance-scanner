import boto3
from botocore.exceptions import ClientError

PUBLIC_ACL_GROUPS = {
    'http://acs.amazonaws.com/groups/global/AllUsers',
    'http://acs.amazonaws.com/groups/global/AuthenticatedUsers'
}

def check_public_buckets():
    s3 = boto3.client('s3')
   
    public_bucket = []
    public_bucket_acl = []
    public_access_block = []
    errors = []

    try:
        paginator = s3.get_paginator('list_buckets')

        for page in paginator.paginate():
            for bucket in page.get('Buckets', []):
                try:
                    policy_status = s3.get_bucket_policy_status(
                        Bucket=bucket['Name']
                    )

                    if policy_status['PolicyStatus']['IsPublic']:
                        public_bucket.append({
                            'Name': bucket['Name'],
                            'CreationDate': str(bucket['CreationDate']),
                            'BucketArn': f"arn:aws:s3:::{bucket['Name']}"
                        })

                except ClientError as e:
                    error_code = e.response['Error']['Code']

                    if error_code != "NoSuchBucketPolicy":
                        error = (
                            f"Could not check bucket {bucket['Name']}: {e}"
                        )
                        errors.append(error)
                        print(error)
                    
                try:
                    acl_response = s3.get_bucket_acl(
                        Bucket=bucket['Name']
                    )

                    for grant in acl_response.get('Grants', []):
                        grantee = grant.get('Grantee', {})
                        group_uri = grantee.get('URI')

                        if group_uri in PUBLIC_ACL_GROUPS:
                            public_bucket_acl.append({
                                'Name': bucket['Name'],
                                'Grantee': group_uri,
                                'Permission': grant.get('Permission')
                            })

                except ClientError as e:
                    error = (
                        f"Could not check ACL for bucket "
                        f"{bucket['Name']}: {e}"
                    )
                    errors.append(error)
                    print(error)
                try:
                    block_response = s3.get_public_access_block(
                        Bucket=bucket['Name']
                    )

                    configuration = block_response[
                        'PublicAccessBlockConfiguration'
                    ]

                    required_settings = [
                        'BlockPublicAcls',
                        'IgnorePublicAcls',
                        'BlockPublicPolicy',
                        'RestrictPublicBuckets'
                    ]

                    missing_settings = [
                        setting
                        for setting in required_settings
                        if not configuration.get(setting, False)
                    ]

                    if missing_settings:
                        public_access_block.append({
                            'Name': bucket['Name'],
                            'MissingSettings': missing_settings
                        })

                except ClientError as e:
                    error_code = e.response['Error']['Code']

                    if error_code == 'NoSuchPublicAccessBlockConfiguration':
                        public_access_block.append({
                            'Name': bucket['Name'],
                            'MissingSettings': [
                                'BlockPublicAcls',
                                'IgnorePublicAcls',
                                'BlockPublicPolicy',
                                'RestrictPublicBuckets'
                            ],
                            'Status': 'NotConfigured'
                        })
                    else:
                        error = (
                            f"Could not check Block Public Access for "
                            f"bucket {bucket['Name']}: {e}"
                        )
                        errors.append(error)
                        print(error)

    except ClientError as e:
        errors.append(f"Could not list S3 buckets: {e}")
        print(errors[-1])

    result = {
        'Public_bucket': public_bucket,
        'Public_bucket_ACL': public_bucket_acl,
        'Public_access_block': public_access_block,
        'errors': errors
    }

    return result


if __name__ == "__main__":
    result = check_public_buckets()
    print(result)
