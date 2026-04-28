using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using GreatechApp.Services;

namespace GreatechApp.ModuleComponent.Motor.ViewModels
{
    #region GantryFaceplateViewModel

    /// <summary>
    /// Observable model for a single Gantry faceplate card.
    /// One instance per physical gantry (LF / LR / RF / RR).
    /// Bound to the reusable GantryFaceplateStyle ControlTemplate.
    /// </summary>
    public sealed partial class GantryFaceplateViewModel : ObservableObject
    {
        private readonly INavigationService _nav;

        #region Identity

        /// <summary>Card heading text, e.g. "GANTRY LEFT FRONT".</summary>
        [ObservableProperty]
        private string _title = string.Empty;

        /// <summary>Footer index label, e.g. "Gantry 1".</summary>
        [ObservableProperty]
        private string _gantryIndex = string.Empty;

        /// <summary>Short badge label, e.g. "LF".</summary>
        [ObservableProperty]
        private string _badge = string.Empty;

        /// <summary>Navigation key passed to INavigationService.NavigateTo().</summary>
        public string RouteKey { get; }

        #endregion

        #region Live Status

        /// <summary>True when the gantry has completed initialisation and is ready.</summary>
        [ObservableProperty]
        [NotifyPropertyChangedFor(nameof(StatusText))]
        [NotifyPropertyChangedFor(nameof(ReadyLedColor))]
        [NotifyPropertyChangedFor(nameof(ReadyLabelColor))]
        [NotifyPropertyChangedFor(nameof(CardBorderColor))]
        private bool _isReady;

        /// <summary>True when an active fault is present on any axis of this gantry.</summary>
        [ObservableProperty]
        [NotifyPropertyChangedFor(nameof(StatusText))]
        [NotifyPropertyChangedFor(nameof(FaultLedColor))]
        [NotifyPropertyChangedFor(nameof(FaultLabelColor))]
        [NotifyPropertyChangedFor(nameof(CardBorderColor))]
        private bool _hasFault;

        /// <summary>True when all safety interlocks for this gantry are satisfied.</summary>
        [ObservableProperty]
        [NotifyPropertyChangedFor(nameof(SafetyText))]
        [NotifyPropertyChangedFor(nameof(SafetyLedColor))]
        [NotifyPropertyChangedFor(nameof(SafetyLabelColor))]
        [NotifyPropertyChangedFor(nameof(SafetyBoxBackground))]
        [NotifyPropertyChangedFor(nameof(SafetyBoxBorderColor))]
        [NotifyPropertyChangedFor(nameof(CardBorderColor))]
        private bool _isSafetyOk = true;

        /// <summary>True while the gantry is executing a move or initialisation sequence.</summary>
        [ObservableProperty]
        [NotifyPropertyChangedFor(nameof(StatusText))]
        private bool _isBusy;

        #endregion

        #region Derived Display Helpers

        /// <summary>Single-line status summary shown in the card footer area.</summary>
        public string StatusText =>
            _hasFault   ? "FAULT"        :
            !_isSafetyOk ? "SAFETY ERR"  :
            _isBusy      ? "BUSY"         :
            _isReady     ? "READY"        : "IDLE";

        // Ready LED and label colors
        public string ReadyLedColor   => _isReady && !_hasFault ? "#66BB6A" : "#3E4E60";
        public string ReadyLabelColor => _isReady && !_hasFault ? "#66BB6A" : "#556070";

        // Fault LED and label colors
        public string FaultLedColor   => _hasFault ? "#EF5350" : "#3E4E60";
        public string FaultLabelColor => _hasFault ? "#EF5350" : "#556070";

        // Safety box colors
        public string SafetyText           => _isSafetyOk ? "OK"     : "NOT OK";
        public string SafetyLedColor       => _isSafetyOk ? "#66BB6A" : "#EF5350";
        public string SafetyLabelColor     => _isSafetyOk ? "#66BB6A" : "#EF5350";
        public string SafetyBoxBackground  => _isSafetyOk ? "#0D1F10"  : "#2D1B1B";
        public string SafetyBoxBorderColor => _isSafetyOk ? "#2E4A32"  : "#7A2020";

        // Card border color driven by the combined state
        public string CardBorderColor =>
            _hasFault    ? "#EF5350" :
            !_isSafetyOk ? "#FFA726" :
            _isReady     ? "#66BB6A" : "#2E3A48";

        #endregion

        #region Constructor

        public GantryFaceplateViewModel(
            string title,
            string gantryIndex,
            string badge,
            string routeKey,
            INavigationService nav,
            bool isReady    = false,
            bool hasFault   = false,
            bool isSafetyOk = true)
        {
            _title       = title;
            _gantryIndex = gantryIndex;
            _badge       = badge;
            RouteKey     = routeKey;
            _nav         = nav;
            _isReady     = isReady;
            _hasFault    = hasFault;
            _isSafetyOk  = isSafetyOk;
        }

        #endregion

        #region Commands

        [RelayCommand]
        private void Navigate() => _nav.NavigateTo(RouteKey);

        /// <summary>
        /// Called when MachineModeChangedMessage is received.
        /// Navigation is always allowed, so no re-evaluation is needed here.
        /// The guard belongs on motion/IO commands inside GantryAxisPage.
        /// </summary>
        public void NotifyModeChanged() { }

        #endregion
    }

    #endregion
}
