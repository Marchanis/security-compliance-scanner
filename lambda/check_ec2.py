
import boto3
from botocore.exceptions import ClientError

RISKY_PORTS = [22, 3389, 5432, 3306, 1433, 27017, 6379]
RISKY_UDP_PORTS = [161, 1434, 1900, 11211]
WIDE_PORT_RANGE_THRESHOLD = 1000

def check_ec2_sg(region_name=None):
    ec2 = boto3.client('ec2', region_name=region_name)

    try:
        paginator = ec2.get_paginator('describe_security_groups')

        all_sgs = []
        

        for page in paginator.paginate():
            all_sgs.extend(page['SecurityGroups'])

    except ClientError as e:
        print(f"AWS rejected the request: {e}")
        return {
            'Security_Group': [],
            'All_Traffic': [],
            'Wide_Port_Range': [],
            'errors': [str(e)]
        }

    public_sg = []
    all_traffic = []
    wide_port_ranges = []

    for sg in all_sgs:
        for permission in sg["IpPermissions"]:

            for ip_range in permission.get("IpRanges", []):
                if permission["IpProtocol"] == '-1' and ip_range["CidrIp"] == "0.0.0.0/0":
                    all_traffic.append({
                        'GroupId': sg['GroupId'],
                        'GroupName': sg['GroupName'],
                        'CidrIp': ip_range['CidrIp']
                    })
                    continue

                if (
                    permission["IpProtocol"] in ["tcp", "udp"]
                    and any(
                        permission.get("FromPort", -1) <= port <= permission.get("ToPort", -1)
                        for port in (
                            RISKY_PORTS
                            if permission["IpProtocol"] == "tcp"
                            else RISKY_UDP_PORTS
                        )
                    )
                    and ip_range["CidrIp"] == "0.0.0.0/0"
                ):

                    public_sg.append({
                        'GroupId': sg['GroupId'],
                        'GroupName': sg['GroupName'],
                        'Protocol': permission['IpProtocol'],
                        'FromPort': permission.get('FromPort'),
                        'ToPort': permission.get('ToPort'),
                        'CidrIp': ip_range['CidrIp']
                    })
                if (
                    permission["IpProtocol"] in ["tcp", "udp"]
                    and permission.get("FromPort") is not None
                    and permission.get("ToPort") is not None
                    and permission["ToPort"] - permission["FromPort"] + 1
                    >= WIDE_PORT_RANGE_THRESHOLD
                    and ip_range["CidrIp"] == "0.0.0.0/0"
                ):
                    wide_port_ranges.append({
                        'GroupId': sg['GroupId'],
                        'GroupName': sg['GroupName'],
                        'FromPort': permission['FromPort'],
                        'ToPort': permission['ToPort'],
                        'Protocol': permission['IpProtocol'],
                        'CidrIp': ip_range['CidrIp']
                    })

            for ip_range6 in permission.get("Ipv6Ranges", []):
                if permission["IpProtocol"] == '-1' and ip_range6["CidrIpv6"] == "::/0":
                    all_traffic.append({
                        'GroupId': sg['GroupId'],
                        'GroupName': sg['GroupName'],
                        'CidrIpv6': ip_range6['CidrIpv6']
                    })
                    continue
                if (
                    permission["IpProtocol"] in ["tcp", "udp"]
                    and any(
                        permission.get("FromPort", -1) <= port <= permission.get("ToPort", -1)
                        for port in (
                            RISKY_PORTS
                            if permission["IpProtocol"] == "tcp"
                            else RISKY_UDP_PORTS
                        )
                    )
                    and ip_range6["CidrIpv6"] == "::/0"
                ):
                    public_sg.append({
                        'GroupId': sg['GroupId'],
                        'GroupName': sg['GroupName'],
                        'Protocol': permission['IpProtocol'],
                        'FromPort': permission.get('FromPort'),
                        'ToPort': permission.get('ToPort'),
                        'CidrIpv6': ip_range6['CidrIpv6']
                    })

                if (
                    permission["IpProtocol"] in ["tcp", "udp"]
                    and permission.get("FromPort") is not None
                    and permission.get("ToPort") is not None
                    and permission["ToPort"] - permission["FromPort"] + 1
                    >= WIDE_PORT_RANGE_THRESHOLD
                    and ip_range6["CidrIpv6"] == "::/0"
                ):
                    wide_port_ranges.append({
                        'GroupId': sg['GroupId'],
                        'GroupName': sg['GroupName'],
                        'FromPort': permission['FromPort'],
                        'ToPort': permission['ToPort'],
                        'Protocol': permission['IpProtocol'],
                        'CidrIpv6': ip_range6['CidrIpv6']
                    })

    result = {
        'Security_Group': public_sg,
        'All_Traffic': all_traffic,
        'Wide_Port_Range': wide_port_ranges,
        'errors': []
    }

    return result


if __name__ == "__main__":
    result = check_ec2_sg()
    print(result)
