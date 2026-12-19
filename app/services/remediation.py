"""Generate provider-specific CLI and API remediation snippets."""

from __future__ import annotations


def aws_delete_unattached_ebs(volume_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"#!/usr/bin/env bash\n"
        f"set -euo pipefail\n"
        f"# FinOps decommission — unattached EBS | CHANGE TICKET REQUIRED\n"
        f"REGION={region}\n"
        f"VOLUME_ID={volume_id}\n"
        f"aws ec2 describe-volumes --volume-ids \"$VOLUME_ID\" --region \"$REGION\" "
        f"--query 'Volumes[0].{{State:State,Attachments:Attachments}}'\n"
        f"aws ec2 create-snapshot --volume-id \"$VOLUME_ID\" --description "
        f"\"finops-pre-decommission-$VOLUME_ID\" --region \"$REGION\"\n"
        f"aws ec2 delete-volume --volume-id \"$VOLUME_ID\" --region \"$REGION\"\n"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.delete_volume(VolumeId='{volume_id}')"
    )
    return cli, api


def aws_stop_idle_ec2(instance_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"# Confirm low utilization before action\n"
        f"aws cloudwatch get-metric-statistics --namespace AWS/EC2 "
        f"--metric-name CPUUtilization --dimensions Name=InstanceId,Value={instance_id} "
        f"--statistics Average --period 86400 --start-time $(date -u -d '7 days ago' +%Y-%m-%dT%H:%M:%SZ) "
        f"--end-time $(date -u +%Y-%m-%dT%H:%M:%SZ) --region {region}\n"
        f"# Stop idle instance (prefer stop over terminate for reversibility)\n"
        f"aws ec2 stop-instances --instance-ids {instance_id} --region {region}"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.stop_instances(InstanceIds=['{instance_id}'])"
    )
    return cli, api


def aws_release_elastic_ip(allocation_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"aws ec2 describe-addresses --allocation-ids {allocation_id} --region {region}\n"
        f"aws ec2 release-address --allocation-id {allocation_id} --region {region}"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.release_address(AllocationId='{allocation_id}')"
    )
    return cli, api


def aws_delete_idle_rds(db_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"aws rds create-db-snapshot --db-instance-identifier {db_id} "
        f"--db-snapshot-identifier {db_id}-pre-decommission --region {region}\n"
        f"aws rds delete-db-instance --db-instance-identifier {db_id} "
        f"--skip-final-snapshot --region {region}"
    )
    api = (
        f"rds = boto3.client('rds', region_name='{region}')\n"
        f"rds.delete_db_instance(DBInstanceIdentifier='{db_id}', SkipFinalSnapshot=True)"
    )
    return cli, api


def aws_rightsize_ec2(instance_id: str, region: str, target_type: str) -> tuple[str, str]:
    cli = (
        f"# Right-size after validating app SLOs\n"
        f"aws ec2 stop-instances --instance-ids {instance_id} --region {region}\n"
        f"aws ec2 wait instance-stopped --instance-ids {instance_id} --region {region}\n"
        f"aws ec2 modify-instance-attribute --instance-id {instance_id} "
        f"--instance-type '{{\\\"Value\\\": \\\"{target_type}\\\"}}' --region {region}\n"
        f"aws ec2 start-instances --instance-ids {instance_id} --region {region}"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.stop_instances(InstanceIds=['{instance_id}'])\n"
        f"waiter = ec2.get_waiter('instance_stopped')\n"
        f"waiter.wait(InstanceIds=['{instance_id}'])\n"
        f"ec2.modify_instance_attribute(InstanceId='{instance_id}', "
        f"InstanceType={{'Value': '{target_type}'}})\n"
        f"ec2.start_instances(InstanceIds=['{instance_id}'])"
    )
    return cli, api


def aws_delete_snapshot(snapshot_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"aws ec2 describe-snapshots --snapshot-ids {snapshot_id} --region {region}\n"
        f"aws ec2 delete-snapshot --snapshot-id {snapshot_id} --region {region}"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.delete_snapshot(SnapshotId='{snapshot_id}')"
    )
    return cli, api


def aws_delete_nat(nat_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"aws ec2 describe-nat-gateways --nat-gateway-ids {nat_id} --region {region}\n"
        f"aws ec2 delete-nat-gateway --nat-gateway-id {nat_id} --region {region}"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.delete_nat_gateway(NatGatewayId='{nat_id}')"
    )
    return cli, api


def aws_terminate_stopped(instance_id: str, region: str) -> tuple[str, str]:
    cli = (
        f"# Stopped instances still accrue EBS cost — terminate if obsolete\n"
        f"aws ec2 terminate-instances --instance-ids {instance_id} --region {region}"
    )
    api = (
        f"ec2 = boto3.client('ec2', region_name='{region}')\n"
        f"ec2.terminate_instances(InstanceIds=['{instance_id}'])"
    )
    return cli, api


def azure_delete_unattached_disk(disk_id: str, resource_group: str) -> tuple[str, str]:
    disk_name = disk_id.split("/")[-1] if "/" in disk_id else disk_id
    cli = (
        f"# Confirm disk ManagedBy is empty\n"
        f"az disk show --name {disk_name} --resource-group {resource_group} "
        f"--query '{{name:name,managedBy:managedBy,diskState:diskState}}'\n"
        f"az disk delete --name {disk_name} --resource-group {resource_group} --yes"
    )
    api = (
        f"from azure.identity import DefaultAzureCredential\n"
        f"from azure.mgmt.compute import ComputeManagementClient\n"
        f"client = ComputeManagementClient(DefaultAzureCredential(), '<subscription_id>')\n"
        f"client.disks.begin_delete('{resource_group}', '{disk_name}').result()"
    )
    return cli, api


def azure_deallocate_idle_vm(vm_id: str, resource_group: str) -> tuple[str, str]:
    vm_name = vm_id.split("/")[-1] if "/" in vm_id else vm_id
    cli = (
        f"az vm get-instance-view --name {vm_name} --resource-group {resource_group} "
        f"--query instanceView.statuses\n"
        f"az vm deallocate --name {vm_name} --resource-group {resource_group}"
    )
    api = (
        f"from azure.identity import DefaultAzureCredential\n"
        f"from azure.mgmt.compute import ComputeManagementClient\n"
        f"client = ComputeManagementClient(DefaultAzureCredential(), '<subscription_id>')\n"
        f"client.virtual_machines.begin_deallocate('{resource_group}', '{vm_name}').result()"
    )
    return cli, api


def azure_delete_unused_public_ip(ip_id: str, resource_group: str) -> tuple[str, str]:
    ip_name = ip_id.split("/")[-1] if "/" in ip_id else ip_id
    cli = (
        f"az network public-ip show --name {ip_name} --resource-group {resource_group}\n"
        f"az network public-ip delete --name {ip_name} --resource-group {resource_group}"
    )
    api = (
        f"from azure.identity import DefaultAzureCredential\n"
        f"from azure.mgmt.network import NetworkManagementClient\n"
        f"client = NetworkManagementClient(DefaultAzureCredential(), '<subscription_id>')\n"
        f"client.public_ip_addresses.begin_delete('{resource_group}', '{ip_name}').result()"
    )
    return cli, api


def azure_rightsize_vm(vm_id: str, resource_group: str, target_sku: str) -> tuple[str, str]:
    vm_name = vm_id.split("/")[-1] if "/" in vm_id else vm_id
    cli = (
        f"az vm deallocate --name {vm_name} --resource-group {resource_group}\n"
        f"az vm resize --name {vm_name} --resource-group {resource_group} --size {target_sku}\n"
        f"az vm start --name {vm_name} --resource-group {resource_group}"
    )
    api = (
        f"# Resize via ComputeManagementClient.virtual_machines.begin_update "
        f"with hardware_profile.vm_size='{target_sku}'"
    )
    return cli, api


def azure_delete_snapshot(snap_id: str, resource_group: str) -> tuple[str, str]:
    name = snap_id.split("/")[-1] if "/" in snap_id else snap_id
    cli = f"az snapshot delete --name {name} --resource-group {resource_group} --yes"
    api = (
        f"from azure.mgmt.compute import ComputeManagementClient\n"
        f"client.snapshots.begin_delete('{resource_group}', '{name}').result()"
    )
    return cli, api


def tag_enforcement_cli(provider: str, resource_id: str, region: str, resource_group: str) -> tuple[str, str]:
    if provider == "aws":
        cli = (
            f"aws resourcegroupstaggingapi tag-resources --resource-arn-list {resource_id} "
            f"--tags Owner=platform,Env=prod,costCenter=finops --region {region}"
        )
        api = "boto3.client('resourcegroupstaggingapi').tag_resources(...)"
        return cli, api
    cli = (
        f"az tag create --resource-id {resource_id} "
        f"--tags Owner=platform Env=prod costCenter=finops"
    )
    api = "# Use ResourceManagementClient.tags.begin_create_or_update_at_scope"
    return cli, api


RIGHTSIZE_MAP = {
    "m5.xlarge": "m5.large",
    "m5.2xlarge": "m5.xlarge",
    "r5.large": "m5.large",
    "Standard_D4s_v3": "Standard_D2s_v3",
    "Standard_D8s_v3": "Standard_D4s_v3",
    "Standard_E4s_v3": "Standard_D2s_v3",
}


def suggest_rightsize(instance_type: str | None) -> str:
    if not instance_type:
        return "m5.large"
    return RIGHTSIZE_MAP.get(instance_type, "m5.large" if "Standard_" not in instance_type else "Standard_D2s_v3")


def build_remediation(
    provider: str,
    category: str,
    resource_id: str,
    region: str = "",
    resource_group: str = "rg-finops",
    instance_type: str | None = None,
) -> tuple[str, str]:
    provider = provider.lower()
    category = category.lower()
    region = region or ("us-east-1" if provider == "aws" else "eastus")

    if provider == "aws":
        if category == "unattached_disk":
            return aws_delete_unattached_ebs(resource_id, region)
        if category == "idle_vm":
            return aws_stop_idle_ec2(resource_id, region)
        if category == "unattached_ip":
            return aws_release_elastic_ip(resource_id, region)
        if category == "idle_database":
            return aws_delete_idle_rds(resource_id, region)
        if category == "oversized_compute":
            return aws_rightsize_ec2(resource_id, region, suggest_rightsize(instance_type))
        if category == "old_snapshot":
            return aws_delete_snapshot(resource_id, region)
        if category == "unused_nat":
            return aws_delete_nat(resource_id, region)
        if category == "stopped_instance_billed":
            return aws_terminate_stopped(resource_id, region)
        if category == "missing_tags":
            return tag_enforcement_cli("aws", resource_id, region, resource_group)

    if provider == "azure":
        if category == "unattached_disk":
            return azure_delete_unattached_disk(resource_id, resource_group)
        if category == "idle_vm":
            return azure_deallocate_idle_vm(resource_id, resource_group)
        if category == "unattached_ip":
            return azure_delete_unused_public_ip(resource_id, resource_group)
        if category == "oversized_compute":
            return azure_rightsize_vm(resource_id, resource_group, suggest_rightsize(instance_type))
        if category == "old_snapshot":
            return azure_delete_snapshot(resource_id, resource_group)
        if category == "missing_tags":
            return tag_enforcement_cli("azure", resource_id, region, resource_group)

    cli = f"# Manual review required for {provider}/{category} resource {resource_id}"
    api = f"# No automated remediation template for {provider}/{category}"
    return cli, api
