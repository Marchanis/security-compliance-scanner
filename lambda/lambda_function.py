import boto3
import os 
import check_iam
import check_ec2
import check_rds
import check_s3
import region_utils
import json

def run_check(check_name, check_function, empty_result):
    try:
        return check_function()

    except Exception as error:
        print(f"{check_name} check failed: {error}")

        result = empty_result.copy()
        result["errors"] = [str(error)]

        return result

def run_regional_checks(check_name, check_function, regions, empty_result):
    result = {
        key: [] for key in empty_result
    }

    for region in regions:
        region_result = run_check(
            f"{check_name} ({region})",
            lambda region=region: check_function(region_name=region),
            empty_result
        )

        for key in empty_result:
            if key == "errors":
                result["errors"].extend(
                    f"{region}: {error}"
                    for error in region_result["errors"]
                )
            else:
                result[key].extend(
                    {**finding, "Region": region}
                    for finding in region_result[key]
                )

    return result

def lambda_handler(event, context):
    try:
        regions = region_utils.get_enabled_regions()
        region_discovery_errors = []
    except Exception as error:
        print(f"Region discovery failed: {error}")
        regions = []
        region_discovery_errors = [str(error)]
    result = {
                'checking_iam': run_check(
                    "IAM",
                    check_iam.check_iam_mfa,
                    {'NO_MFA_Users': [], 'errors': []}
                ),

                'checking_ec2': run_regional_checks(
                    "EC2",
                    check_ec2.check_ec2_sg,
                    regions,
                    {
                        'Security_Group': [],
                        'All_Traffic': [],
                        'Wide_Port_Range': [],
                        'errors': []
                    }
                ),

                'checking_s3': run_check(
                    "S3",
                    check_s3.check_public_buckets,
                    {
                        'Public_bucket': [],
                        'Public_bucket_ACL': [],
                        'Public_access_block': [],
                        'errors': []
                    }
                ),

                'checking_rds': run_regional_checks(
                    "RDS",
                    check_rds.check_rds_encryption,
                    regions,
                    {
                        'RDS_unencrypted': [],
                        'Publicly_Accesible': [],
                        'errors': []
                    }
                )}
    
    findings = {
        'IAM': result['checking_iam']['NO_MFA_Users'],
        'EC2_Risky_Ports': result['checking_ec2']['Security_Group'],
        'EC2_All_Traffic': result['checking_ec2']['All_Traffic'],
        'EC2_Wide_Port_Range': result['checking_ec2']['Wide_Port_Range'],
        'S3_Public_Policy': result['checking_s3']['Public_bucket'],
        'S3_Public_ACL': result['checking_s3']['Public_bucket_ACL'],
        'S3_Block_Public_Access': result['checking_s3']['Public_access_block'],
        'RDS_Unencrypted': result['checking_rds']['RDS_unencrypted'],
        'RDS_Public': result['checking_rds']['Publicly_Accesible']
    }
    errors = {
        'IAM': result['checking_iam']['errors'],
        'EC2': result['checking_ec2']['errors'],
        'S3': result['checking_s3']['errors'],
        'RDS': result['checking_rds']['errors'],
        'Region_Discovery': region_discovery_errors,
    }
  
    has_findings = any(findings.values())
    has_errors = any(errors.values())



    sns = boto3.client('sns')

    if has_findings or has_errors:
        message = json.dumps(
            {
                'findings': findings,
                'errors': errors
            },
            indent=2,
            default=str
        )

        if has_findings and has_errors:
            subject = 'Security Scanner: Findings and Errors'
        elif has_findings:
            subject = 'Security Scanner: Security Findings'
        else:
            subject = 'Security Scanner: Inspection Errors'

        sns.publish(
            TopicArn=os.environ['SNS_TOPIC_ARN'],
            Message=message,
            Subject=subject
        )
    else:
        print("Security scan completed successfully. No findings or errors.")
    return result
       

if __name__ == "__main__":
    result = lambda_handler({}, None)