from app.services.remediation import build_remediation


def test_aws_unattached_disk_cli():
    cli, api = build_remediation("aws", "unattached_disk", "vol-abc", region="us-west-2")
    assert "delete-volume" in cli
    assert "vol-abc" in cli
    assert "delete_volume" in api


def test_azure_idle_vm_cli():
    cli, api = build_remediation(
        "azure",
        "idle_vm",
        "/subscriptions/x/resourceGroups/rg-finops/providers/Microsoft.Compute/virtualMachines/idle-etl-vm",
        resource_group="rg-finops",
    )
    assert "az vm deallocate" in cli
    assert "begin_deallocate" in api


def test_unknown_falls_back():
    cli, api = build_remediation("gcp", "something", "res-1")
    assert "Manual review" in cli
    assert "No automated" in api
