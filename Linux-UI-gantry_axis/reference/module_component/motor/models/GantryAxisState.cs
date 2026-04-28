using CommunityToolkit.Mvvm.ComponentModel;

namespace GreatechApp.ModuleComponent.Motor.Models
{
    #region GantryAxisState

    /// <summary>
    /// Observable state for a single physical axis (e.g. LF_Z, LF_X, LF_Y).
    /// One instance is created per axis name in GantryAxisConfig.AxisNames.
    /// The ViewModel holds a collection of these; the View binds to the
    /// currently selected one via GantryAxisViewModel.SelectedAxis.
    /// </summary>
    public sealed partial class GantryAxisState : ObservableObject
    {
        #region Identity

        /// <summary>
        /// Short display label shown on the axis selector card (e.g. "Z", "X", "Y").
        /// Derived from the last character of the full axis name.
        /// </summary>
        [ObservableProperty]
        private string _axisLabel = string.Empty;

        /// <summary>
        /// Full gRPC axis name sent as TargetAxis (e.g. "LF_Z").
        /// </summary>
        [ObservableProperty]
        private string _axisName = string.Empty;

        #endregion

        #region Live Feedback

        /// <summary>Current commanded/feedback position in mm.</summary>
        [ObservableProperty]
        private double _positionMm;

        /// <summary>Current velocity in mm/s.</summary>
        [ObservableProperty]
        private double _velocityMmS;

        /// <summary>True when axis has completed a home sequence.</summary>
        [ObservableProperty]
        private bool _isHomed;

        /// <summary>Active fault code from gRPC (0 = no fault).</summary>
        [ObservableProperty]
        private uint _faultCode;

        // ?? Live feedback — proto fields 6-8 ?????????????????????????????????????????

        /// <summary>
        /// True when the servo drive is powered and enabled (from proto servo_enabled).
        /// Authoritative feedback from the Linux/ROS2 side.
        /// </summary>
        [ObservableProperty]
        private bool _servoEnabled;

        /// <summary>
        /// True when the last commanded move has finished (from proto move_complete).
        /// Resets to false when a new motion command is issued.
        /// </summary>
        [ObservableProperty]
        private bool _isMoveComplete;

        /// <summary>
        /// Human-readable error/status text from the servo driver (from proto error_message).
        /// Empty string means no error.
        /// </summary>
        [ObservableProperty]
        private string _servoErrorMessage = string.Empty;

        #endregion

        #region Local UI State

        /// <summary>
        /// Tracked locally for UI toggle state.
        /// When the server populates servo_enabled, prefer ServoEnabled for authoritative feedback.
        /// </summary>
        [ObservableProperty]
        private bool _isServoOn;

        /// <summary>True when jog mode is armed (jog buttons become active).</summary>
        [ObservableProperty]
        private bool _isJogEnabled;

        /// <summary>True while a jog command is being held down.</summary>
        [ObservableProperty]
        private bool _isJogging;

        #endregion

        #region Derived Display Helpers

        /// <summary>Formatted position string for UI (e.g. "12.345 mm").</summary>
        public string PositionDisplay => $"{_positionMm:F3} mm";

        /// <summary>Formatted velocity string for UI (e.g. "50.00 mm/s").</summary>
        public string VelocityDisplay => $"{_velocityMmS:F2} mm/s";

        /// <summary>True if a non-zero fault code is active.</summary>
        public bool HasFault => _faultCode != 0;

        /// <summary>Fault display string (e.g. "ERROR (5)" or "NONE").</summary>
        public string FaultDisplay => _faultCode != 0 ? $"ERROR ({_faultCode})" : "NONE";

        // Derived display helpers for newer feedback fields

        /// <summary>True when ServoErrorMessage is non-empty.</summary>
        public bool HasServoError => !string.IsNullOrEmpty(_servoErrorMessage);

        /// <summary>Move-complete display string (e.g. "COMPLETE" or "IN MOTION").</summary>
        public string MoveCompleteDisplay => _isMoveComplete ? "COMPLETE" : "IN MOTION";

        #endregion

        #region Property Change Hooks

        partial void OnPositionMmChanged(double value)  { OnPropertyChanged(nameof(PositionDisplay)); }
        partial void OnVelocityMmSChanged(double value) { OnPropertyChanged(nameof(VelocityDisplay)); }
        partial void OnFaultCodeChanged(uint value)
        {
            OnPropertyChanged(nameof(HasFault));
            OnPropertyChanged(nameof(FaultDisplay));
        }
        partial void OnIsMoveCompleteChanged(bool value)     { OnPropertyChanged(nameof(MoveCompleteDisplay)); }
        partial void OnServoErrorMessageChanged(string value) { OnPropertyChanged(nameof(HasServoError)); }

        #endregion

        #region Constructor

        public GantryAxisState(string axisName)
        {
            _axisName  = axisName;
            _axisLabel = axisName.Contains('_')
                ? axisName[(axisName.LastIndexOf('_') + 1)..]
                : axisName;
        }

        #endregion
    }

    #endregion
}
