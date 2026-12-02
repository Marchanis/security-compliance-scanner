import boto3


def get_enabled_regions():
    ec2 = boto3.client("ec2")

    response = ec2.describe_regions(AllRegions=False)

    regions = [
        region["RegionName"]
        for region in response.get("Regions", [])
    ]

    return sorted(regions)