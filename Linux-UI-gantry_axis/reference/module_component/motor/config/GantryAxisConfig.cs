using System.Collections.Generic;
using NXS_2025_002.Protos;

namespace GreatechApp.ModuleComponent.Motor.Config
{
    #region GantryAxisConfig

    /// <summary>
    /// Immutable wiring record for one gantry instance.
    /// Each of the 4 gantries carries a unique config that is injected
    /// into the shared GantryAxisViewModel — no page duplication needed.
    ///
    /// Proto contract notes:
    ///   - GantryId enum only has GANTRY_MAIN (field 1).  All 4 gantries
    ///     therefore report under GANTRY_MAIN in MachineStatus.gantry.
    ///   - The 4-gantry distinction is carried by the axis name prefix in
    ///     AxisControlCMD.target_axis / AxisMotionCMD.target_axis strings
    ///     (e.g. "LF_Z", "LR_X") — no proto change required.
    ///   - AxisStatus has no servo_on feedback field; IsServoOn is tracked
    ///     locally in GantryAxisState and confirmed by command reply only.
    /// </summary>
    public sealed record GantryAxisConfig(
        /// <summary>Navigation key used by NavigationService (e.g. "LeftFront").</summary>
        string GantryKey,

        /// <summary>Human-readable name shown in the page header.</summary>
        string DisplayName,

        /// <summary>Short badge label shown next to the header (e.g. "LF").</summary>
        string Badge,

        /// <summary>Accent colour hex for this gantry's badge/border.</summary>
        string AccentHex,

        /// <summary>
        /// Proto GantryId used to filter GantryStatus from MachineStatus.gantry.
        /// All 4 gantries use GantryId.GantryMain because the current proto
        /// contract defines only one GantryId value (GANTRY_MAIN = 1).
        /// The per-gantry distinction is resolved via axis name prefixes.
        /// </summary>
        GantryId GrpcGantryId,

        /// <summary>
        /// Ordered axis names passed as target_axis in gRPC commands.
        /// Must match the axis_name values reported in AxisStatus from the server.
        /// Prefix convention: [GantryBadge]_[Axis] — e.g. "LF_X", "LF_Y", "LF_Z".
        /// Order follows XYZ: index 0 = X (default selected), 1 = Y, 2 = Z.
        /// </summary>
        IReadOnlyList<string> AxisNames
    )
    {
        /// <summary>
        /// All four gantry configurations keyed by GantryKey (case-insensitive).
        /// NavigationService resolves the correct config from the navigation
        /// parameter string passed by GantryModulePage.
        /// </summary>
        public static IReadOnlyDictionary<string, GantryAxisConfig> Registry { get; } =
            new Dictionary<string, GantryAxisConfig>(System.StringComparer.OrdinalIgnoreCase)
            {
                // Left-side gantries
                ["LeftFront"] = new GantryAxisConfig(
                    GantryKey:    "LeftFront",
                    DisplayName:  "Left Gantry Front Axis",
                    Badge:        "LF",
                    AccentHex:    "#00BFFF",
                    GrpcGantryId: GantryId.GantryMain,
                    AxisNames:    ["LF_X", "LF_Y"]),

                ["LeftRear"] = new GantryAxisConfig(
                    GantryKey:    "LeftRear",
                    DisplayName:  "Left Gantry Rear Axis",
                    Badge:        "LR",
                    AccentHex:    "#66BB6A",
                    GrpcGantryId: GantryId.GantryMain,
                    AxisNames:    ["LR_X", "LR_Y", "LR_Z"]),

                // Right-side gantries
                ["RightFront"] = new GantryAxisConfig(
                    GantryKey:    "RightFront",
                    DisplayName:  "Right Gantry Front Axis",
                    Badge:        "RF",
                    AccentHex:    "#FFA726",
                    GrpcGantryId: GantryId.GantryMain,
                    AxisNames:    ["RF_X", "RF_Y", "RF_Z"]),

                ["RightRear"] = new GantryAxisConfig(
                    GantryKey:    "RightRear",
                    DisplayName:  "Right Gantry Rear Axis",
                    Badge:        "RR",
                    AccentHex:    "#EF5350",
                    GrpcGantryId: GantryId.GantryMain,
                    AxisNames:    ["RR_X", "RR_Y", "RR_Z"]),
            };
    }

    #endregion
}
