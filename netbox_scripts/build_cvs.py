from os import getenv
import os
from extras.scripts import *
import netaddr
from ipam.utils import get_next_available_prefix

from dcim.models import DeviceType, Manufacturer, Site, InterfaceTemplate, Region, Device, Location, DeviceRole
from ipam.models import ASN, VRF
from utilities.exceptions import AbortScript
from django.conf import settings
import csv
import logging

# Test function Import
from django.test import TestCase
from django.test import tag
from extras.models import CustomField
from inspect import getframeinfo, stack
import logging

try:
    from extras.choices import CustomFieldTypeChoices
except ImportError:
    # >4.0.5 changes
    from core.choices import CustomFieldTypeChoices
try:
    from core.models import ObjectType

    IS_4_0 = True
    IS_3_0 = False
except ImportError:
    from django.contrib.contenttypes.models import ContentType

    IS_4_0 = False
    IS_3_0 = True

logger = logging.getLogger("netbox.scripts.build_cvs")


def replace_logging(class_to_modify: Script):
    """Utility function to replace NetBox script logging methods with a custom logger within the CI/CD pipeline."""

    def log(msg, obj=None):
        logger.critical(f"{class_to_modify.__class__.__name__}: {msg}")

    class_to_modify.log_debug = log
    class_to_modify.log_info = log
    class_to_modify.log_warning = log
    class_to_modify.log_success = log
    class_to_modify.log_failure = log


def build_custom_fields():
    """Build and configure custom fields for campus devices.

    Creates custom fields for BGP AS, IBGP configuration, leaf peer objects,
    management SVI subnet, MLAG pair settings, and MLAG side designation.

    Returns:
        dict: Dictionary of created CustomField objects keyed by field name.
    """
    BUILD_CF = [
        {"name": "peer_obj", "type": CustomFieldTypeChoices.TYPE_OBJECT, "assigned_object": Device, "related_object": Device},
        {"name": "ibgp_side", "type": CustomFieldTypeChoices.TYPE_TEXT, "assigned_object": Device},
        {"name": "text_data_a", "type": CustomFieldTypeChoices.TYPE_TEXT, "assigned_object": Device},
        {"name": "text_data_b", "type": CustomFieldTypeChoices.TYPE_TEXT, "assigned_object": Device},
        {"name": "text_data_c", "type": CustomFieldTypeChoices.TYPE_TEXT, "assigned_object": Device},
        {"name": "ans_obj", "type": CustomFieldTypeChoices.TYPE_OBJECT, "assigned_object": Device, "related_object": ASN},
    ]
    cf = {}
    for data in BUILD_CF:
        kwargs = {
            "name": data["name"],
            "type": data["type"],
            "required": False,
        }
        if IS_3_0:
            # This 3.X code can be removed in production
            logger.critical(f"Using ContentType for custom field creation for {data['name']}")
            assigned_object = ContentType.objects.get_for_model(data["assigned_object"])
            related_object = ContentType.objects.get_for_model(data["related_object"]) if "related_object" in data else None
            kwargs["object_type"] = related_object
        else:
            # This is >4.X code
            logger.critical(f"Using ObjectType for custom field creation for {data['name']}")
            assigned_object = ObjectType.objects.get_for_model(data["assigned_object"])
            related_object = ObjectType.objects.get_for_model(data["related_object"]) if "related_object" in data else None
            kwargs["related_object_type"] = related_object

        if data["type"] == CustomFieldTypeChoices.TYPE_OBJECT:
            cf[data["name"]] = CustomField.objects.create(**kwargs)
        else:
            cf[data["name"]] = CustomField.objects.create(**kwargs)
        if IS_3_0:
            # This is 3.X code and can be removed in production
            cf[data["name"]].content_types.set([assigned_object])
        else:
            # This is >4.X code
            cf[data["name"]].object_types.set([assigned_object])
        cf[data["name"]].save()
    return cf


def build_base_devices(*, NEEDED_INTERFACES=None, INTERFACE_ACCESS=30):
    """Build base device types and templates for campus network.

    Creates manufacturers, device types, interface templates, sites,
    regions, and locations needed for campus network infrastructure.

    Args:
        NEEDED_INTERFACES: Dictionary mapping interface names to device type requirements.
            Defaults to standard campus interface layout if None.
        INTERFACE_ACCESS: Number of access interfaces to create per device type.
            Defaults to 30.

    Returns:
        dict: Dictionary containing device types, interface templates, sites,
            locations, and roles needed for device provisioning.
    """
    _ = build_custom_fields()
    DEVICES = ["BSP", "CSP", "CLF"]
    if NEEDED_INTERFACES == None:
        NEEDED_INTERFACES = {}
        NEEDED_INTERFACES["LOOPBACK-0"] = {"BSP": True, "CSP": True, "CLF": True}
        NEEDED_INTERFACES["LOOPBACK-1"] = {"BSP": True, "CSP": True, "CLF": True}
        NEEDED_INTERFACES["LOOPBACK-2"] = {"BSP": True, "CSP": True, "CLF": True}
        NEEDED_INTERFACES["SPINE-UPLINK-1"] = {"BSP": True, "CSP": True, "CLF": True}
        NEEDED_INTERFACES["SPINE-UPLINK-2"] = {"BSP": True, "CSP": True, "CLF": True}
        NEEDED_INTERFACES["PORT-CHANNEL-2000"] = {"BSP": True, "CSP": True, "CLF": False}
        NEEDED_INTERFACES["PORT-CHANNEL-2000-CHILD"] = {"BSP": True, "CSP": True, "CLF": False}
    logger = logging.getLogger(__name__)

    device_objs = {"DeviceType": {}, "InterfaceTemplate": {}}
    vrf, _ = VRF.objects.get_or_create(name="Default", enforce_unique=False)
    arista, _ = Manufacturer.objects.get_or_create(name="Arista")
    region_us, _ = Region.objects.get_or_create(name="United States of America", slug="US")
    region_mi, _ = Region.objects.get_or_create(name="Michigan", slug="MI", parent=region_us)
    device_objs["site"], _ = Site.objects.get_or_create(name="MI99", custom_field_data={"City": "Detroit"}, region=region_mi)
    device_objs["location"], _ = Location.objects.get_or_create(name="Default Location", site=device_objs["site"])
    device_objs["roles"] = {}
    for role in ["BSP", "CSP", "CLF"]:
        role_obj, _ = DeviceRole.objects.get_or_create(name=role, slug=role.lower(), color="ff0000")
        device_objs["roles"][role] = role_obj
    for device in DEVICES:
        device_type_obj, _ = DeviceType.objects.get_or_create(model=device, slug=device, manufacturer=arista, part_number=f"PART-{device}")
        device_objs["DeviceType"][device] = device_type_obj
        device_objs["InterfaceTemplate"][device] = {}
        for x in range(INTERFACE_ACCESS):
            interface_name = f"Ethernet{x}"
            in_t, _ = InterfaceTemplate.objects.get_or_create(
                device_type=device_type_obj, name=interface_name, label=device_type_obj.model, type="1000base-t"
            )
            device_objs["InterfaceTemplate"][device][interface_name] = in_t

        for interface_name in NEEDED_INTERFACES:
            if NEEDED_INTERFACES[interface_name][device]:
                in_t, _ = InterfaceTemplate.objects.get_or_create(
                    device_type=device_type_obj, name=interface_name, label=interface_name, type="1000base-t"
                )
                device_objs["InterfaceTemplate"][device][interface_name] = in_t
    return device_objs


@tag("pre_rkt_test")
class test_build_location(TestCase):
    """Test cases for CampusPushButtonGetBuilding script.

    Validates IP prefix allocation, token processing for building layout,
    and complete script execution workflow.
    """

    def test_run(self):
        device_objs = build_base_devices()
        test_data = {
            "bsp_model": device_objs["DeviceType"]["BSP"],
            "csp_model": device_objs["DeviceType"]["CSP"],
            "clf_model": device_objs["DeviceType"]["CLF"],
            "site": device_objs["site"],
            "building_ip": netaddr.IPSet(["10.1.0.0/16"]),
            "up1_ip": netaddr.IPSet(["10.2.0.0/24"]),
            "up2_ip": netaddr.IPSet(["10.3.0.0/24"]),
            "lo0_ip": netaddr.IPSet(["10.4.0.0/24"]),
            "lo1_ip": netaddr.IPSet(["10.5.0.0/24"]),
            "lo2_ip": netaddr.IPSet(["10.6.0.0/24"]),
            "network_ip": netaddr.IPSet(["10.7.0.0/16"]),
            "built_commands": "02C1-05,01C1-05",
            "bsp_built_commands": "02C1",
        }
        class_to_test = build_location()
        replace_logging(class_to_test)
        class_to_test.CSV_OUT_PATH = os.path.join(getenv("ROCKET_ARTIFACTS_PATH", "/tmp/store_artifacts"), "CampusBuilding")
        class_to_test.run(test_data, False)


class build_location(Script):
    DEBUG = str(os.getenv("DEBUG")).lower() == "true"
    BASE_URL = "/media/CampusPushButtonGetBuilding"

    def __init__(self, *args, **kwargs):
        """Initialize script with default values and tracking variables."""
        super().__init__(*args, **kwargs)
        self.CSV_OUT_PATH = os.path.join(settings.MEDIA_ROOT, "CampusBuilding")

    if DEBUG:
        # DEV
        DEFAULT_MANUFACTURER = 2  # NetBox Database PK/ID
        DEFAULT_BSP_MODEL = 10  # NetBox Database PK/ID
        DEFAULT_CSP_MODEL = 20  # NetBox Database PK/ID
        DEFAULT_CLF_MODEL = 30  # NetBox Database PK/ID
        DEFAULT_SITE = None
        DEFAULT_BUILDING_IP = "10.0.0.0/16"
        DEFAULT_NETWORK_IP = "10.6.0.0/19"
        DEFAULT_UP1_IP = "10.1.0.0/24"
        DEFAULT_UP2_IP = "10.2.0.0/24"
        DEFAULT_LO0_IP = "10.3.0.0/24"
        DEFAULT_LO1_IP = "10.4.0.0/24"
        DEFAULT_LO2_IP = "10.5.0.0/24"
        DEFAULT_BUILT_COMMANDS = "02C1-05,01C1-05"
        DEFAULT_BSP_BUILT_COMMANDS = "02C1"
        DEFAULT_BGP_ASN = None

    else:  # pragma: no cover
        # PROD
        DEFAULT_MANUFACTURER = None
        DEFAULT_BSP_MODEL = None
        DEFAULT_CSP_MODEL = None
        DEFAULT_CLF_MODEL = None
        DEFAULT_SITE = None
        DEFAULT_BUILDING_IP = None
        DEFAULT_NETWORK_IP = None
        DEFAULT_UP1_IP = None
        DEFAULT_UP2_IP = None
        DEFAULT_LO0_IP = None
        DEFAULT_LO1_IP = None
        DEFAULT_LO2_IP = None
        DEFAULT_BUILT_COMMANDS = None
        DEFAULT_BSP_BUILT_COMMANDS = None
        DEFAULT_BGP_ASN = None

    #######################################################
    #######################################################
    #
    # META(data) Class used by the form functions to generate the needed "screens" for the user
    class Meta:
        name = "CAMPUS - Push Button Get Building"
        description = ""
        field_order = [
            "manufacturer",
            "bsp_model",
            "csp_model",
            "clf_model",
            "site",
            "building_ip",
            "network_ip",
            "up1_ip",
            "up2_ip",
            "lo0_ip",
            "lo1_ip",
            "lo2_ip",
            "built_commands",
            "bsp_built_commands",
        ]

    manufacturer = ObjectVar(
        description="Manufacturer of the Switch",
        default=DEFAULT_MANUFACTURER,
        model=Manufacturer,
        required=False,
        label="Device Manufacturer",
    )
    # The model of the device
    bsp_model = ObjectVar(
        label="Building Spines",
        default=DEFAULT_BSP_MODEL,
        model=DeviceType,
        required=True,
        query_params={"manufacturer_id": "$manufacturer"},
        description="Device Model",
    )
    csp_model = ObjectVar(
        label="Closet Spines",
        default=DEFAULT_CSP_MODEL,
        model=DeviceType,
        required=True,
        query_params={"manufacturer_id": "$manufacturer"},
        description="Device Model",
    )
    clf_model = ObjectVar(
        label="Closet Leafs",
        default=DEFAULT_CLF_MODEL,
        model=DeviceType,
        required=True,
        query_params={"manufacturer_id": "$manufacturer"},
        description="Device Model",
    )
    site = ObjectVar(
        description="Site Name",
        default=DEFAULT_SITE,
        model=Site,
        required=True,
        label="Site Name",
    )
    building_ip = IPAddressWithMaskVar(
        description="IP for the site Users Subnets",
        label="IP for the Site Users Subnets",
        default=DEFAULT_BUILDING_IP,
    )
    network_ip = IPAddressWithMaskVar(
        description="IP for the MGT Network",
        label="IP for the Site MGT Network Gear",
        default=DEFAULT_NETWORK_IP,
    )
    up1_ip = IPAddressWithMaskVar(
        description="/24 IP for the Uplinks Network for CSP",
        label="Ethernet49 Subnet",
        default=DEFAULT_UP1_IP,
    )
    up2_ip = IPAddressWithMaskVar(
        description="/24 IP for the Uplinks Network for CSP",
        label="Ethernet50 Subnet",
        default=DEFAULT_UP2_IP,
    )
    lo0_ip = IPAddressWithMaskVar(
        description="/24 IP for the Loopback0 Network",
        label="Loopback0 Subnet",
        default=DEFAULT_LO0_IP,
    )
    lo1_ip = IPAddressWithMaskVar(
        description="/24 IP for the Loopback1 Network",
        label="Loopback1 Subnet",
        default=DEFAULT_LO1_IP,
    )
    lo2_ip = IPAddressWithMaskVar(
        description="/24 IP for the Loopback2 Network",
        label="Loopback2 Subnet",
        default=DEFAULT_LO2_IP,
    )
    built_commands = StringVar(
        label="Building's Floor Magic Tokens",
        default=DEFAULT_BUILT_COMMANDS,
        required=True,
        description="{2 Digit Floor Number}{2 Digit IDF Locations - N#,E#,W#,S#,C#}-{1-2 Digit Number of Leafs} Example: 01C1-05,03C1-03,02C1-10",
    )
    # ([0-9]+[A-Za-z]+[0-9]+-[0-9]+,)
    bsp_built_commands = StringVar(
        label="Building Spines' Floor Magic Token (where is it located)",
        default=DEFAULT_BSP_BUILT_COMMANDS,
        required=True,
        description="{2 Digit Floor Number}{2 Digit IDF Locations - N#,E#,W#,S#,C#} Example: 02C1",
    )
    bgp_asn = ObjectVar(
        description="ASN for the BGP Peering",
        default=DEFAULT_BGP_ASN,
        model=ASN,
        required=False,
        label="BGP ASN",
    )

    def verify_get_next_available_prefix(self, ipset: netaddr.IPSet, prefix_size: int):
        """Verify and allocate next available IP prefix.

        Checks that the IPSet has sufficient available IPs for the requested
        prefix size and allocates the next available prefix.

        Args:
            ipset: IPSet containing available IP addresses.
            prefix_size: Size of prefix to allocate (e.g., 24 for /24).

        Returns:
            IPNetwork: The allocated IP prefix.
        """
        return_ip = get_next_available_prefix(ipset, prefix_size)
        if return_ip == None:
            self.log_failure(f"{ipset = }")
            self.log_failure(f"{prefix_size = }")
            AbortScript("Not enough IPs in the IDF network to support the number of VLANs.  Please fix and try again.")
        return return_ip

    def verify_get_next_available_prefix_host_list(self, ipset: netaddr.IPSet, prefix_size: int) -> list:
        """Allocate subnet and return list of host IPs.

        Allocates the next available subnet from the IPSet and returns
        a list of all usable host IP addresses within that subnet.

        Args:
            ipset: IPSet containing available IP addresses.
            prefix_size: Size of prefix to allocate (e.g., 24 for /24).

        Returns:
            list: List of IPAddress objects representing host addresses in the subnet.
        """
        self.log_debug(f"verify_get_next_available_prefix_last_IP({ipset = }, {prefix_size = })")
        return_data = self.verify_get_next_available_prefix(ipset, prefix_size)
        ip_network = netaddr.IPNetwork(return_data)
        return list(ip_network.iter_hosts())

    #######################################################
    #######################################################
    #
    # The Worker
    def run(self, data: dict, commit: bool):
        device_data = []
        device_base = {
            "site": data["site"],
            "location": "",
            "rack": "",
            "device-role": "",
            "device-model": "",
            "device-name": "",
            "device-sn": "",
            "device-mac": "",
            "uplink1_interface": "",
            "uplink1_ip": "",
            "uplink2_interface": "",
            "uplink2_ip": "",
            "Loopback0": "",
            "Loopback1": "",
            "Loopback2": "",
            "Vlan204": "",
            "BGP_ASN": "65501",
            "IBGP_PEER": "",
        }
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here

        BSP01 = device_base.copy()
        BSP01["device-name"] = f"{data['site']}-{data['bsp_built_commands']}-BSP01"
        BSP01["device-role"] = "BSP"
        BSP01["device-model"] = data["bsp_model"]
        BSP01["uplink1_ip"] = self.verify_get_next_available_prefix_host_list(data["up1_ip"], 31)[-1]
        BSP01["uplink2_ip"] = self.verify_get_next_available_prefix_host_list(data["up2_ip"], 31)[-1]
        BSP01["IBGP_PEER"] = f"{data['site']}-{data['bsp_built_commands']}-BSP02"
        device_data.append(BSP01)
        BSP02 = device_base.copy()
        BSP02["device-name"] = f"{data['site']}-{data['bsp_built_commands']}-BSP02"
        BSP02["device-role"] = "BSP"
        BSP02["device-model"] = data["bsp_model"]
        BSP02["uplink1_ip"] = self.verify_get_next_available_prefix_host_list(data["up1_ip"], 31)[-1]
        BSP02["uplink2_ip"] = self.verify_get_next_available_prefix_host_list(data["up2_ip"], 31)[-1]
        BSP02["IBGP_PEER"] = f"{data['site']}-{data['bsp_built_commands']}-BSP01"
        device_data.append(BSP02)
        CSP01 = device_base.copy()
        CSP01["device-name"] = f"{data['site']}-{data['bsp_built_commands']}-CSP01"
        CSP01["device-role"] = "CSP"
        CSP01["device-model"] = data["csp_model"]
        CSP01["uplink1_ip"] = self.verify_get_next_available_prefix_host_list(data["up1_ip"], 31)[-1]
        CSP01["uplink2_ip"] = self.verify_get_next_available_prefix_host_list(data["up2_ip"], 31)[-1]
        CSP01["IBGP_PEER"] = f"{data['site']}-{data['bsp_built_commands']}-CSP02"
        device_data.append(CSP01)
        CSP02 = device_base.copy()
        CSP02["device-name"] = f"{data['site']}-{data['bsp_built_commands']}-CSP02"
        CSP02["device-role"] = "CSP"
        CSP02["device-model"] = data["csp_model"]
        CSP02["uplink1_ip"] = self.verify_get_next_available_prefix_host_list(data["up1_ip"], 31)[-1]
        CSP02["uplink2_ip"] = self.verify_get_next_available_prefix_host_list(data["up2_ip"], 31)[-1]
        CSP02["IBGP_PEER"] = f"{data['site']}-{data['bsp_built_commands']}-CSP01"
        device_data.append(CSP02)
        CLF01 = device_base.copy()
        CLF01["device-name"] = f"{data['site']}-{data['bsp_built_commands']}-CLF01"
        CLF01["device-role"] = "CLF"
        CLF01["device-model"] = data["clf_model"]
        CLF01["uplink1_ip"] = self.verify_get_next_available_prefix_host_list(data["up1_ip"], 31)[-1]
        CLF01["uplink2_ip"] = self.verify_get_next_available_prefix_host_list(data["up2_ip"], 31)[-1]
        CLF01["IBGP_PEER"] = f"{data['site']}-{data['bsp_built_commands']}-CLF02"
        device_data.append(CLF01)
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here
        # -- SNIP -- Full Business Logic, Error checking and Guardrails Here

        # Save out the CSV file for Device On-Boarding
        file = "device_onboarding.csv"
        msg = "Device On-Boarding"
        if not os.path.exists(self.CSV_OUT_PATH):
            os.makedirs(self.CSV_OUT_PATH)  # pragma: no cover
        filename = os.path.join(self.CSV_OUT_PATH, file)
        # open the file for writing
        with open(filename, "w") as f:
            w = csv.writer(f)
            w.writerow(device_data[0].keys())
            for row_data in device_data:
                w.writerow(row_data.values())
        # Log the link to the GUI
        url_file = f"{self.BASE_URL}/{file}"
        self.log_info(
            f"{msg} file can be found here: <a href='{url_file}'>{file}</a> Please download this file as it will get overwritten when this script is ran again<br>"
        )
