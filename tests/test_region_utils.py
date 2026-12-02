from unittest.mock import patch, MagicMock
from region_utils import get_enabled_regions


def test_get_enabled_regions_returns_sorted_region_names():
    fake_ec2 = MagicMock()

    fake_ec2.describe_regions.return_value = {
        "Regions": [
            {"RegionName": "eu-west-1"},
            {"RegionName": "us-east-1"},
            {"RegionName": "ap-south-1"}
        ]
    }

    with patch("region_utils.boto3.client", return_value=fake_ec2):
        result = get_enabled_regions()

    assert result == [
        "ap-south-1",
        "eu-west-1",
        "us-east-1"
    ]

    fake_ec2.describe_regions.assert_called_once_with(
        AllRegions=False
    )

def test_get_enabled_regions_raises_error_when_aws_call_fails():
    fake_ec2 = MagicMock()
    fake_ec2.describe_regions.side_effect = Exception("AWS API error")

    with patch("region_utils.boto3.client", return_value=fake_ec2):
        try:
            get_enabled_regions()
            assert False, "Expected an exception"
        except Exception as error:
            assert str(error) == "AWS API error"