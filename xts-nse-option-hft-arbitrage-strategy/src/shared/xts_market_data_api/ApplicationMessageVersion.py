"""
================================================================================
XTS APPLICATION MESSAGE VERSION - BINARY PROTOCOL VERSIONS
================================================================================

PURPOSE:
    Defines binary message protocol version enumeration for XTS market data
    packets. Used to identify packet format during deserialization and handle
    version-specific parsing logic.

COMPONENT:
    Market Data Layer - Binary Protocol Constants

LIVE TRADING ROLE:
    1. Identifies binary packet format version during parsing
    2. Enables backward compatibility with older packet formats
    3. Determines presence of optional fields (sequence numbers, etc.)
    4. Validates packet structure matches expected version
    5. Supports protocol upgrades without breaking existing parsers

    CRITICAL: Version mismatches can cause parsing errors and corrupted data.
    Always check message version before parsing binary packets.

================================================================================
ENUMERATION
================================================================================

CLASS: ApplicationMessageVersion(Enum)
    Enumeration of XTS binary message protocol versions.

    VERSION HISTORY:
        Version_1 (1):
            - Legacy format (oldest)
            - Basic market data fields
            - No sequence numbers
            - Limited metadata

        Version_1_0_1_0969 (2):
            - Added extended fields
            - Improved timestamp precision
            - Additional market statistics

        Version_1_0_1_2879 (3):
            - Enhanced market depth support
            - More bid/ask levels
            - Additional order book metrics

        Version_1_0_1_2983 (4):
            - Current version (latest)
            - Added sequence numbers for packet ordering
            - Skip bytes field for forward compatibility
            - Full feature set

    MEMBERS:
        Version_1 = 1
            Legacy version (v1.0.0 or earlier)

        Version_1_0_1_0969 = 2
            Version 1.0.1 build 0969

        Version_1_0_1_2879 = 3
            Version 1.0.1 build 2879

        Version_1_0_1_2983 = 4
            Version 1.0.1 build 2983 (current)

================================================================================
USAGE EXAMPLES
================================================================================

EXAMPLE 1: Version-Based Parsing
    from xts_market_data_api.ApplicationMessageVersion import ApplicationMessageVersion
    from xts_market_data_api.binary_reader import BinaryReader

    def parse_packet(binary_data):
        reader = BinaryReader(binary_data)

        # Read message version
        msg_version = reader.read_uint16()

        # Parse based on version
        if msg_version >= ApplicationMessageVersion.Version_1_0_1_2983.value:
            # Latest format - has sequence number
            seq_number = reader.read_uint64()
            skip_bytes = reader.read_int32()
            print(f"Version 4+ packet, seq={seq_number}")
        else:
            # Older format - no sequence number
            seq_number = None
            skip_bytes = 0
            print(f"Legacy packet version {msg_version}")

        # Continue parsing common fields
        # ...

EXAMPLE 2: Validating Protocol Version
    def validate_version(msg_version):
        supported_versions = [
            ApplicationMessageVersion.Version_1.value,
            ApplicationMessageVersion.Version_1_0_1_0969.value,
            ApplicationMessageVersion.Version_1_0_1_2879.value,
            ApplicationMessageVersion.Version_1_0_1_2983.value
        ]

        if msg_version not in supported_versions:
            raise ValueError(f"Unsupported protocol version: {msg_version}")

        # Check if deprecated
        if msg_version == ApplicationMessageVersion.Version_1.value:
            logger.warning("Using deprecated Version 1 protocol")

EXAMPLE 3: Feature Detection Based on Version
    def has_sequence_numbers(msg_version):
        \"\"\"Check if version supports sequence numbers\"\"\"
        return msg_version >= ApplicationMessageVersion.Version_1_0_1_2983.value

    def has_enhanced_depth(msg_version):
        \"\"\"Check if version supports enhanced market depth\"\"\"
        return msg_version >= ApplicationMessageVersion.Version_1_0_1_2879.value

    # Usage in parser
    reader = BinaryReader(binary_data)
    version = reader.read_uint16()

    if has_sequence_numbers(version):
        seq = reader.read_uint64()
        # Process with sequence tracking
    else:
        # Process without sequence tracking
        pass

EXAMPLE 4: Version-Specific Field Parsing
    class PacketParser:
        def __init__(self, binary_data):
            self.reader = BinaryReader(binary_data)
            self.version = self.reader.read_uint16()

        def parse(self):
            # Common fields all versions
            app_type = self.reader.read_uint16()
            token_id = self.reader.read_uint64()

            # Version-specific fields
            if self.version >= ApplicationMessageVersion.Version_1_0_1_2983.value:
                return self._parse_v4()
            elif self.version >= ApplicationMessageVersion.Version_1_0_1_2879.value:
                return self._parse_v3()
            elif self.version >= ApplicationMessageVersion.Version_1_0_1_0969.value:
                return self._parse_v2()
            else:
                return self._parse_v1()

        def _parse_v4(self):
            # Parse version 4 specific fields
            seq_num = self.reader.read_uint64()
            skip_bytes = self.reader.read_int32()
            # ... continue parsing
            return {'version': 4, 'seq_num': seq_num, ...}

        def _parse_v3(self):
            # Parse version 3 format
            return {'version': 3, ...}

        def _parse_v2(self):
            # Parse version 2 format
            return {'version': 2, ...}

        def _parse_v1(self):
            # Parse version 1 format
            return {'version': 1, ...}

EXAMPLE 5: Logging Version Information
    def log_version_stats(packets):
        version_counts = defaultdict(int)

        for packet in packets:
            reader = BinaryReader(packet)
            version = reader.read_uint16()
            version_counts[version] += 1

        print("Packet Version Distribution:")
        for version, count in sorted(version_counts.items()):
            version_name = ApplicationMessageVersion(version).name
            print(f"  {version_name}: {count} packets")

        # Output:
        # Packet Version Distribution:
        #   Version_1_0_1_2983: 15234 packets
        #   Version_1_0_1_2879: 42 packets

EXAMPLE 6: Backward Compatibility Handler
    class BackwardCompatibleParser:
        CURRENT_VERSION = ApplicationMessageVersion.Version_1_0_1_2983

        def parse(self, binary_data):
            reader = BinaryReader(binary_data)
            version = reader.read_uint16()

            # Warn if using old protocol
            if version < self.CURRENT_VERSION.value:
                logger.warning(
                    f"Receiving old protocol version {version}, "
                    f"current is {self.CURRENT_VERSION.value}"
                )

            # Parse with appropriate handler
            return self._parse_any_version(reader, version)

        def _parse_any_version(self, reader, version):
            # Parse fields common to all versions
            common_data = self._parse_common(reader)

            # Add version-specific fields
            if version >= ApplicationMessageVersion.Version_1_0_1_2983.value:
                extended_data = self._parse_v4_fields(reader)
                return {**common_data, **extended_data}
            else:
                # Legacy versions - fill in defaults
                return {**common_data, 'seq_num': 0, 'skip_bytes': 0}

================================================================================
VERSION COMPARISON
================================================================================

Comparing versions:
    v1 = ApplicationMessageVersion.Version_1.value
    v4 = ApplicationMessageVersion.Version_1_0_1_2983.value

    if msg_version >= v4:
        # Latest features available
        pass
    elif msg_version >= v1:
        # Basic features only
        pass

Getting version name:
    version_enum = ApplicationMessageVersion(msg_version)
    version_name = version_enum.name
    # Returns: "Version_1_0_1_2983"

Checking specific version:
    if msg_version == ApplicationMessageVersion.Version_1_0_1_2983.value:
        # Exactly version 4
        pass

================================================================================
BINARY PACKET HEADER STRUCTURE
================================================================================

All XTS binary packets start with:
    Offset 0-1: Message Version (uint16)
    Offset 2-3: Application Type (uint16)
    Offset 4-11: Token ID (uint64)

    If version >= Version_1_0_1_2983:
        Offset 12-19: Sequence Number (uint64)
        Offset 20-23: Skip Bytes (int32)
        Offset 24+: Remaining fields

    If version < Version_1_0_1_2983:
        Offset 12+: Remaining fields (no sequence number)

================================================================================
MIGRATION NOTES
================================================================================

When XTS upgrades to a new protocol version:

1. Update enum with new version constant
2. Update parsers to handle new fields
3. Maintain backward compatibility for old versions
4. Test with both old and new packet formats
5. Log warnings when receiving deprecated versions
6. Eventually deprecate and remove old version support

Example migration:
    # Add new version
    class ApplicationMessageVersion(Enum):
        Version_1 = 1
        Version_1_0_1_0969 = 2
        Version_1_0_1_2879 = 3
        Version_1_0_1_2983 = 4
        Version_1_0_1_3000 = 5  # New version

    # Update parser
    if msg_version >= ApplicationMessageVersion.Version_1_0_1_3000.value:
        # Handle new features
        pass

================================================================================
BEST PRACTICES
================================================================================

1. ALWAYS CHECK VERSION:
   Never assume packet format - always read and check version first

2. SUPPORT BACKWARD COMPATIBILITY:
   Handle at least 2-3 previous versions for smooth transitions

3. LOG VERSION CHANGES:
   Track when protocol versions change in production

4. VALIDATE UNKNOWN VERSIONS:
   Reject or warn on unexpected version numbers

5. USE COMPARISON, NOT EQUALITY:
   Use >= for version checks to support future versions:
       if version >= ApplicationMessageVersion.Version_1_0_1_2983.value:
   Not:
       if version == ApplicationMessageVersion.Version_1_0_1_2983.value:

================================================================================
"""

from enum import Enum

class ApplicationMessageVersion(Enum):
    Version_1= 1
    Version_1_0_1_0969= 2
    Version_1_0_1_2879= 3
    Version_1_0_1_2983= 4

