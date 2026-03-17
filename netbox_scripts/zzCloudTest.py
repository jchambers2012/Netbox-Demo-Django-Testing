"""Test scripts for NetBox cloud operations and VLAN management.

This module contains test scripts and utilities for building test devices,
managing VLANs on interfaces, and performing tag operations in NetBox.
It includes performance testing utilities for VLAN operations.

"""

import time
from os import getenv
from extras.scripts import *
from dcim.choices import InterfaceModeChoices, InterfaceTypeChoices
from dcim.models import Device, DeviceType, Interface, Manufacturer, Site, DeviceRole
from ipam.models import VLAN

# Test function Import
from django.test import TestCase, tag
import logging

logger = logging.getLogger("netbox.scripts.zzCloudTest")


def replace_logging(class_to_modify: Script):
    """Utility function to replace NetBox script logging methods with a custom logger within the CI/CD pipeline."""

    def log(msg, obj=None):
        logger.critical(f"{class_to_modify.__class__.__name__}: {msg}")

    class_to_modify.log_debug = log
    class_to_modify.log_info = log
    class_to_modify.log_warning = log
    class_to_modify.log_success = log
    class_to_modify.log_failure = log


@tag("rkt_test_extra")
class TestBuildTestDevices(TestCase):
    """Test case for BuildTestDevices script.

    Verifies that the script correctly creates test devices with the
    specified number of devices, interfaces, and VLANs.
    """

    def test_script(self):
        """Test the BuildTestDevices script execution.

        Creates 5 devices with 5 interfaces each and 5 VLANs, then validates
        that all objects were created correctly with the test sync tag.
        """
        class_to_test = BuildTestDevices()
        replace_logging(class_to_test)
        class_to_test.run({"device_count": 5, "interface_count": 5, "vlan_count": 5}, True)
        devices = Device.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        self.assertEqual(devices.count(), 5)
        for device in devices:
            self.assertEqual(device.interfaces.count(), 5)
        vlans = VLAN.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        self.assertEqual(vlans.count(), 5)


class BuildTestDevices(Script):
    """NetBox script to build dummy devices for testing.

    Creates a specified number of test devices, interfaces, and VLANs
    for testing VLAN synchronization and network operations. All created
    objects are tagged with VLAN_TEST_SYNC_TAG for easy identification.
    """

    class Meta:
        name = "1 - Build dummy Devices"
        scheduling_enabled = False
        description = "Build Dummy Devices for testing"
        job_timeout = 60 * 60 * 8

    default_device_count = 5
    default_interface_count = 5
    default_vlan_count = 50
    device_count = IntegerVar(
        description="Number of Devices to Create",
        default=default_device_count,
    )
    interface_count = IntegerVar(
        description="Number of Interfaces to Create",
        default=default_interface_count,
    )
    vlan_count = IntegerVar(
        description="Number of Interfaces to Create",
        default=default_vlan_count,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ROCKET_IN_CICD_TEST_ENVIRONMENT = getenv("ROCKET_IN_CICD_TEST_ENVIRONMENT", "False").lower() == "true"

    def run(self, data: dict, commit: bool):
        vlan_sync_tag = "VLAN_TEST_SYNC_TAG"

        # Set default values if not provided and 0 is not allowed
        if data.get("device_count", 0) == 0:
            data["device_count"] = self.default_device_count
        if data.get("interface_count", 0) == 0:
            data["interface_count"] = self.default_interface_count
        if data.get("vlan_count", 0) == 0:
            data["vlan_count"] = self.default_vlan_count

        # Get or create required objects
        role, _ = DeviceRole.objects.get_or_create(name="Test Device Role", slug="test-device-role")
        site, _ = Site.objects.get_or_create(name="Test Site")
        manufacturer, _ = Manufacturer.objects.get_or_create(name="Test Manufacturer")
        device_type, _ = DeviceType.objects.get_or_create(model="Test Device Type", manufacturer=manufacturer)

        # Create VLANs
        for i in range(data.get("vlan_count")):
            id = i + 1
            # self.log_debug(f"vlan.get_or_create(vid={id}, name=VLAN{id}, site={site})")
            vlan, _ = VLAN.objects.get_or_create(
                vid=id,
                name=f"VLAN{id}",
                site=site,
            )
            vlan.full_clean()
            vlan.save()
            vlan.tags.add(vlan_sync_tag)
            # self.log_debug(f"Created VLAN{i}")
        self.log_success(f"Created {data.get('vlan_count')} VLANs")

        # Create devices with interfaces
        for i in range(data.get("device_count")):
            id = i + 1
            self.log_debug(f"Creating Device {id:03d}")
            device, _ = Device.objects.get_or_create(
                name=f"test-device-{id:03d}",
                device_type=device_type,
                site=site,
                role=role,
            )
            device.full_clean()
            device.save()
            device.tags.add(vlan_sync_tag)
            self.log_success(f"Created Device {device.name}")

            # Create interfaces for the device
            for j in range(data.get("interface_count")):
                id = j + 1
                # self.log_debug(f"Creating Interface {id}")
                interface, _ = Interface.objects.get_or_create(
                    device=device,
                    name=f"eth{id}",
                    type=InterfaceTypeChoices.TYPE_1GE_FIXED,
                    mode=InterfaceModeChoices.MODE_TAGGED,
                )
                interface.full_clean()
                interface.save()
                interface.tags.add(vlan_sync_tag)
                self.log_debug(f"Created Interface {interface.device.name} - {interface.name}")
        self.log_success(f"Created {device} with {data.get('interface_count')} Interfaces")


@tag("rkt_test_extra")
class TestAddVLANsToInterfaces(TestCase):
    """Test case for AddVLANsToInterfaces script.

    Validates that VLANs are correctly added to interfaces using
    the loop-based method.
    """

    def test_script(self):
        """Test adding VLANs to interfaces.

        Builds test devices first, then adds VLANs to all interfaces
        and verifies proper tagging.
        """
        build = BuildTestDevices()
        replace_logging(build)
        build.run({}, True)
        class_to_test = AddVLANsToInterfaces()
        replace_logging(class_to_test)
        class_to_test.run({}, True)
        interfaces = Interface.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        vlans = VLAN.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        for i in interfaces:
            tagged_vlans = i.tagged_vlans.all()
            for v in vlans:
                self.assertTrue(v in tagged_vlans)


class AddVLANsToInterfaces(Script):
    """Add VLANs to interfaces using iterative method.

    This script simulates the worst-case scenario by adding all VLANs to
    each interface using a loop. It measures performance metrics to compare
    with the bulk add method.
    """

    class Meta:
        name = "2a - Add dummy VLANs to Interfaces"
        scheduling_enabled = False
        description = ""

        description = "Prod Script calculates a delta between what in on the interface and what should be on the interface"
        description += " And then adds the missing VLANs.  This script simulate worst case by adding all the VLANs to the "
        description += "interface using the loop i_obj.tagged_vlans.add(v)"
        job_timeout = 60 * 60 * 8

    def __init__(self, *args, **kwargs):
        """Initialize the script and environment settings."""
        super().__init__(*args, **kwargs)
        self.ROCKET_IN_CICD_TEST_ENVIRONMENT = getenv("ROCKET_IN_CICD_TEST_ENVIRONMENT", "False").lower() == "true"

    def run(self, data: dict, commit: bool):
        """Execute VLAN addition to interfaces using loop method.

        Args:
            data: Dictionary.
            commit: Boolean indicating whether to commit changes.

        Returns:
            None. Logs timing information for each interface processed.
        """
        vlan_sync_tag = "VLAN_TEST_SYNC_TAG"

        interfaces = Interface.objects.filter(tags__name=vlan_sync_tag)
        vlans = VLAN.objects.filter(tags__name=vlan_sync_tag)
        # Prod Script calculates a delta between what in on the interface and what should be on the interface
        # And then adds the missing VLANs.  This script simulate worst case by adding all the VLANs to the interface
        vlan_times = []
        interface_times = []

        for i in interfaces:
            i.snapshot()
            interface_start_time = time.time()

            for v in vlans:
                vlan_start_time = time.time()
                i.tagged_vlans.add(v)
                vlan_end_time = time.time()

                vlan_times.append(vlan_end_time - vlan_start_time)
            i.full_clean()
            i.save()
            interface_end_time = time.time()
            interface_time_delta = interface_end_time - interface_start_time
            interface_times.append(interface_time_delta)
            self.log_info(f"{i.device.name} - {i.name} took {interface_time_delta:.6f} seconds")

        # Calculate averages
        average_vlan_time = sum(vlan_times) / len(vlan_times) if vlan_times else 0
        average_interface_time = sum(interface_times) / len(interface_times) if interface_times else 0

        # Output the averages
        self.log_info(f"Average time to add a VLAN: {average_vlan_time:.6f} seconds")
        self.log_info(f"Average time to process an interface: {average_interface_time:.6f} seconds")


@tag("rkt_test_extra")
class TestAddVLANsToInterfacesBulk(TestCase):
    """Test case for AddVLANsToInterfaces script.

    Validates that VLANs are correctly added to interfaces using
    the loop-based method.
    """

    def test_script(self):
        """Test adding VLANs to interfaces.

        Builds test devices first, then adds VLANs to all interfaces
        and verifies proper tagging.
        """
        build = BuildTestDevices()
        replace_logging(build)
        build.run({}, True)
        class_to_test = AddVLANsToInterfacesBulk()
        replace_logging(class_to_test)
        class_to_test.run({}, True)
        interfaces = Interface.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        vlans = VLAN.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        for i in interfaces:
            tagged_vlans = i.tagged_vlans.all()
            for v in vlans:
                self.assertTrue(v in tagged_vlans)


class AddVLANsToInterfacesBulk(Script):
    """Add VLANs to interfaces using bulk method.

    This script adds all VLANs to interfaces using the bulk add operation
    (i.tagged_vlans.add(*vlans_ids)) which is more efficient than the
    iterative method. Performance metrics are logged for comparison.
    """

    class Meta:
        name = "2b - Add dummy VLANs to Interfaces - Bulk"
        scheduling_enabled = False
        description = ""

        description = "Prod Script calculates a delta between what in on the interface and what should be on the interface"
        description += " And then adds the missing VLANs.  This script simulate worst case by adding all the VLANs to the"
        description += " interface using the i.tagged_vlans.add(*vlans_ids)"
        job_timeout = 60 * 60 * 8

    def __init__(self, *args, **kwargs):
        """Initialize the script and environment settings."""
        super().__init__(*args, **kwargs)
        self.ROCKET_IN_CICD_TEST_ENVIRONMENT = getenv("ROCKET_IN_CICD_TEST_ENVIRONMENT", "False").lower() == "true"

    def run(self, data: dict, commit: bool):
        """Execute VLAN addition to interfaces using bulk method.

        Args:
            data: Dictionary.
            commit: Boolean indicating whether to commit changes.

        Returns:
            None. Logs timing information for each interface processed.
        """
        vlan_sync_tag = "VLAN_TEST_SYNC_TAG"

        interfaces = Interface.objects.filter(tags__name=vlan_sync_tag)
        vlans = VLAN.objects.filter(tags__name=vlan_sync_tag)

        # Pre-fetch all VLAN IDs for bulk operation
        vlans_ids = [v.id for v in vlans]
        # Prod Script calculates a delta between what in on the interface and what should be on the interface
        # And then adds the missing VLANs.  This script simulate worst case by adding all the VLANs to the interface
        vlan_times = []
        interface_times = []

        for i in interfaces:
            # Take snapshot before making changes for audit trail
            i.snapshot()
            interface_start_time = time.time()
            vlan_start_time = time.time()

            # Add all VLANs at once (bulk method) - more efficient
            i.tagged_vlans.add(*vlans_ids)
            vlan_end_time = time.time()
            vlan_times.append(vlan_end_time - vlan_start_time)
            i.full_clean()
            i.save()
            interface_end_time = time.time()
            interface_time_delta = interface_end_time - interface_start_time
            interface_times.append(interface_time_delta)
            self.log_info(f"{i.device.name} - {i.name} took {interface_time_delta:.6f} seconds")

        # Calculate averages
        average_vlan_time = sum(vlan_times) / len(vlan_times) if vlan_times else 0
        average_interface_time = sum(interface_times) / len(interface_times) if interface_times else 0

        # Output the averages
        self.log_info(f"Average time to add a VLAN: {average_vlan_time:.6f} seconds")
        self.log_info(f"Average time to process an interface: {average_interface_time:.6f} seconds")


@tag("rkt_test_extra")
class TestClearVLANFromInterfaces(TestCase):
    """Test case for ClearVLANFromTest script.

    Verifies that VLANs can be properly cleared from interfaces
    that were created during testing.
    """

    def test_script(self):
        """Test clearing VLANs from test interfaces.

        Builds test devices, adds VLANs, then clears them and verifies
        all VLANs were removed properly.
        """
        build = BuildTestDevices()
        replace_logging(build)
        build.run({}, True)
        v_add = AddVLANsToInterfaces()
        replace_logging(v_add)
        v_add.run({}, True)
        class_to_test = ClearVLANFromTest()
        replace_logging(class_to_test)
        class_to_test.run({}, True)
        interfaces = Interface.objects.filter(tags__name="VLAN_TEST_SYNC_TAG")
        for i in interfaces:
            self.assertEqual(i.tagged_vlans.count(), 0)


class ClearVLANFromTest(Script):
    """Clear VLANs from test device interfaces.

    Removes all VLANs from interfaces tagged with VLAN_TEST_SYNC_TAG,
    allowing test devices to be reused for subsequent test runs.
    """

    class Meta:
        name = "3 - Clear dummy Devices VLANs on Interfaces"
        scheduling_enabled = False
        description = "Clear all VLANs from Interfaces that were created by the test script so that the test devices can be reused"
        job_timeout = 60 * 60 * 8

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ROCKET_IN_CICD_TEST_ENVIRONMENT = getenv("ROCKET_IN_CICD_TEST_ENVIRONMENT", "False").lower() == "true"

    def run(self, data: dict, commit: bool):
        vlan_sync_tag = "VLAN_TEST_SYNC_TAG"
        interfaces = Interface.objects.filter(tags__name=vlan_sync_tag)
        for i in interfaces:
            i.snapshot()
            i.tagged_vlans.clear()
            i.full_clean()
            i.save()
            self.log_debug(f"Removed VLANs from Interface {i.device.name} - {i.name}")
        self.log_success(f"Removed VLANs from {interfaces.count()} Interfaces")


script_order = (
    BuildTestDevices,
    AddVLANsToInterfaces,
    AddVLANsToInterfacesBulk,
    ClearVLANFromTest,
)
