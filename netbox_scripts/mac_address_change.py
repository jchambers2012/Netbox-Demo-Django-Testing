from extras.scripts import *
from dcim.models import Device, DeviceType, Interface, Manufacturer, Site, DeviceRole

# Test function Import
from django.test import TestCase, tag
import logging

logger = logging.getLogger("netbox.scripts.mac_address_change")

try:
    from dcim.models import MACAddress

    IS_4_0 = True
    IS_3_0 = False
except ImportError:
    IS_4_0 = False
    IS_3_0 = True


def replace_logging(class_to_modify: Script):
    """Utility function to replace NetBox script logging methods with a custom logger within the CI/CD pipeline."""

    def log(msg, obj=None):
        logger.critical(f"{class_to_modify.__class__.__name__}: {msg}")

    class_to_modify.log_debug = log
    class_to_modify.log_info = log
    class_to_modify.log_warning = log
    class_to_modify.log_success = log
    class_to_modify.log_failure = log


@tag("rkt_test")
class test_MacAddressChangeScript(TestCase):
    def setUp(self):
        logger.critical("setUp() - Setting up test environment for MacAddressChangeScript tests.")
        # super().setUp()
        self.arista = Manufacturer.objects.create(name="Arista", slug="arista")
        self.device_type = DeviceType.objects.create(manufacturer=self.arista, model="7050QX-32S", slug="7050qx-32s")
        self.site = Site.objects.create(name="TestSite", slug="testsite")
        self.device_role = DeviceRole.objects.create(name="TestRole", slug="testrole")
        self.device = Device.objects.create(name="TestDevice", device_type=self.device_type, site=self.site, role=self.device_role)
        self.interface = Interface.objects.create(name="TestInterface", device=self.device)
        logger.critical("Completed - setUp()")

    def test_run(self):
        logger.critical("test_run() - Starting test for MacAddressChangeScript.")
        script = MacAddressChange()
        # replace script logging methods with logger.critical to capture all logs during testing
        replace_logging(script)

        mac = "00:1A:2B:3C:4D:5E"
        script.run(data={"mac": mac}, commit=True)
        interface = Interface.objects.filter(device=self.device).first()
        if IS_4_0:
            logger.critical("IS_4_0 is True - Checking MACAddress model for assigned MAC address.")
            mac_entry = interface.mac_addresses.first().mac_address
            self.assertIsNotNone(mac_entry)
            self.assertEqual(mac_entry, mac)
            logger.critical(f"Successfully Completed - test_run() - verified {mac_entry} == {mac}")
        else:
            logger.critical("IS_4_0 is False - Checking Interface model for assigned MAC address.")
            self.assertEqual(interface.mac_address, mac)
            logger.critical(f"Successfully Completed - test_run() - verified {interface.mac_address} == {mac}")


class MacAddressChange(Script):
    class Meta:
        name = "MAC Address Change Script"
        description = "Script to change MAC addresses of device interfaces."

    mac = StringVar(
        label="New MAC Address",
        description="The new MAC address to assign to the interfaces.",
        required=True,
    )

    def run(self, data: dict, commit: bool):
        self.log_info("Starting MAC address change script.")
        self.log_debug(f"Received data: {data}")
        new_mac = data.get("mac")
        # Example logic to change MAC addresses
        devices = Device.objects.all()
        self.log_debug(f"Found {devices.count()} devices to process.")
        for device in devices:
            self.log_info(f"Processing device: {device.name}")
            interfaces = Interface.objects.filter(device=device)
            self.log_debug(f"Found {interfaces.count()} interfaces on device {device.name}")
            for interface in interfaces:
                self.log_info(f"Processing interface: {interface.name}")
                if IS_4_0:
                    MACAddress.objects.create(mac_address=new_mac, assigned_object=interface)
                else:
                    interface.mac_address = new_mac
                if commit:
                    interface.save()
                self.log_info(f"Changed MAC to {new_mac} on interface {interface.name} of device {device.name}")
