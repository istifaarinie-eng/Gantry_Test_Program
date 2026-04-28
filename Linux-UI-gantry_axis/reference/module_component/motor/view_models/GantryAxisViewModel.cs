using System;
using System.Collections.ObjectModel;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using GreatechApp.ModuleComponent.Motor.Config;
using GreatechApp.ModuleComponent.Motor.Models;
using GreatechApp.Services;
using Logic.Communication.Grpc;
using Logic.Communication.Grpc.Helpers;
using P = NXS_2025_002.Protos;

namespace GreatechApp.ModuleComponent.Motor.ViewModels
{
    #region GantryAxisViewModel

    /// <summary>
    /// Handles axis selection, live status updates, and motion commands for a single gantry.
    /// </summary>
    public sealed partial class GantryAxisViewModel : ObservableObject, IDisposable
    {
        #region Dependencies

        private readonly GantryAxisConfig   _config;
        private readonly GrpcCommService    _grpc;
        private readonly INavigationService _nav;

        #endregion

        #region Page identity properties

        public string PageTitle   => $"{_config.DisplayName}  —  Motion Control";
        public string GantryBadge => _config.Badge;
        public string AccentHex   => _config.AccentHex;

        #endregion

        #region Axis collection + selection

        /// <summary>All 3 axes for this gantry (X, Y, Z) — bound to axis selector cards.</summary>
        public ObservableCollection<GantryAxisState> Axes { get; } = [];

        [ObservableProperty]
        [NotifyPropertyChangedFor(nameof(AxisBasicControlTitle))]
        [NotifyPropertyChangedFor(nameof(AxisMotionCommandsTitle))]
        private GantryAxisState? _selectedAxis;

        public string AxisBasicControlTitle   => $"Axis Basic Control  —  AXIS-{_selectedAxis?.AxisLabel ?? "?"}";
        public string AxisMotionCommandsTitle => $"Axis Motion Commands  —  AXIS-{_selectedAxis?.AxisLabel ?? "?"}";

        #endregion

        #region Move input properties

        [ObservableProperty] private double _movePositionMm  = 0.0;
        [ObservableProperty] private double _moveVelocityMmS = 100.0;
        [ObservableProperty] private double _moveAccelMmS2   = 100.0;
        [ObservableProperty] private bool   _isMoveAbsolute  = true;

        #endregion

        #region Connection / busy state

        [ObservableProperty] private bool   _isBusy;
        [ObservableProperty] private string _lastCommandStatus = string.Empty;

        /// <summary>True while the gRPC service is connected.</summary>
        public bool IsConnected => _grpc.State == Logic.Communication.Common.ConnectionState.Connected;

        #endregion

        #region Subscription lifetime

        private CancellationTokenSource? _subscriptionCts;

        #endregion

        #region Constructor

        public GantryAxisViewModel(
            GantryAxisConfig    config,
            GrpcCommService     grpc,
            INavigationService  nav)
        {
            _config = config;
            _grpc   = grpc;
            _nav    = nav;

            foreach (var name in config.AxisNames)
                Axes.Add(new GantryAxisState(name));

            // X is default (index 0, XYZ order)
            _selectedAxis = Axes[0];

            _grpc.StatusReceived += OnStatusReceived;
            _grpc.StateChanged   += OnGrpcStateChanged;
        }

        #endregion

        #region Lifecycle

        public void OnLoaded()
        {
            _subscriptionCts = new CancellationTokenSource();

            // Reset transient UI-only flags each time the page is entered so the
            // view is never stuck with a stale jog-armed or busy state from a
            // previous visit.
            foreach (var axis in Axes)
            {
                axis.IsJogEnabled = false;
                axis.IsJogging    = false;
            }

            IsBusy = false;
            NotifyCommandsCanExecuteChanged();
        }

        public void OnUnloaded()
        {
            _subscriptionCts?.Cancel();
            _subscriptionCts?.Dispose();
            _subscriptionCts = null;
        }

        #endregion

        #region gRPC feedback handlers

        private void OnStatusReceived(P.MachineStatus status)
        {
            // MachineStatus.gantry is singular (GANTRY_MAIN).
            // Filter AxisStatus entries by our axis name prefix (e.g. "LF_X").
            var gantryStatus = status.Gantry;
            if (gantryStatus == null) return;

            foreach (var axisStatus in gantryStatus.Axes)
            {
                var state = Axes.FirstOrDefault(a =>
                    string.Equals(a.AxisName, axisStatus.AxisName, StringComparison.OrdinalIgnoreCase));

                if (state == null) continue;

                // StatusReceived can arrive on a background thread — marshal to UI thread.
                Application.Current?.Dispatcher.BeginInvoke(() =>
                {
                    state.PositionMm         = axisStatus.PosMm;
                    state.VelocityMmS        = axisStatus.VelMmS;
                    state.IsHomed            = axisStatus.Homed;
                    state.FaultCode          = axisStatus.FaultCode;
                    state.ServoEnabled       = axisStatus.ServoEnabled;
                    state.IsMoveComplete     = axisStatus.MoveComplete;
                    state.ServoErrorMessage  = axisStatus.ErrorMessage;
                    // Keep local toggle in sync with authoritative server feedback
                    if (axisStatus.ServoEnabled != state.IsServoOn)
                        state.IsServoOn = axisStatus.ServoEnabled;
                });
            }
        }

        private void OnGrpcStateChanged(Logic.Communication.Common.ConnectionState _)
            => OnPropertyChanged(nameof(IsConnected));

        #endregion

        #region Commands — Axis selection

        [RelayCommand]
        private void SelectAxis(GantryAxisState? axis)
        {
            if (axis != null)
                _selectedAxis = axis;
            // Raise manually because we bypassed the generated setter
            OnPropertyChanged(nameof(SelectedAxis));
            OnPropertyChanged(nameof(AxisBasicControlTitle));
            OnPropertyChanged(nameof(AxisMotionCommandsTitle));
            NotifyCommandsCanExecuteChanged();
        }

        #endregion

        #region Commands — Axis control (AxisControlCMD)

        [RelayCommand(CanExecute = nameof(CanSendCommand))]
        private async Task ToggleServo()
        {
            if (_selectedAxis == null) return;

            var unit = _selectedAxis.IsServoOn
                ? P.AxisControlCMD.Types.Unit.ServoOff
                : P.AxisControlCMD.Types.Unit.ServoOn;

            var reply = await SendAxisControlAsync(unit, _selectedAxis.AxisName);
            if (reply.Ok)
                _selectedAxis.IsServoOn = !_selectedAxis.IsServoOn;
        }

        [RelayCommand(CanExecute = nameof(CanSendAxisMotionCommand))]
        private async Task HomeAxis()
        {
            if (_selectedAxis == null) return;
            await SendAxisControlAsync(P.AxisControlCMD.Types.Unit.HomeAxis, _selectedAxis.AxisName);
        }

        [RelayCommand(CanExecute = nameof(CanSendAxisMotionCommand))]
        private async Task StopAxis()
        {
            if (_selectedAxis == null) return;
            await SendAxisControlAsync(P.AxisControlCMD.Types.Unit.StopAxis, _selectedAxis.AxisName);
        }

        [RelayCommand(CanExecute = nameof(CanSendCommand))]
        private async Task ResetFault()
        {
            if (_selectedAxis == null) return;
            var reply = await SendAxisControlAsync(
                P.AxisControlCMD.Types.Unit.ResetAxisFault, _selectedAxis.AxisName);
            if (reply.Ok)
                _selectedAxis.FaultCode = 0;
        }

        #endregion

        #region Commands — Motion (AxisMotionCMD)

        [RelayCommand(CanExecute = nameof(CanSendAxisMotionCommand))]
        private async Task SubmitMove()
        {
            if (_selectedAxis == null) return;

            var unit = _isMoveAbsolute
                ? P.AxisMotionCMD.Types.Unit.MoveAbs
                : P.AxisMotionCMD.Types.Unit.MoveRel;

            await SendAxisMotionAsync(
                unit,
                _selectedAxis.AxisName,
                posMm:   _isMoveAbsolute ? _movePositionMm : 0,
                deltaMm: _isMoveAbsolute ? 0 : _movePositionMm,
                velMmS:  _moveVelocityMmS,
                accMmS2: _moveAccelMmS2);
        }

        [RelayCommand(CanExecute = nameof(CanJog))]
        private async Task JogPositiveStart()
        {
            if (_selectedAxis == null) return;
            _selectedAxis.IsJogging = true;
            await SendAxisMotionAsync(
                P.AxisMotionCMD.Types.Unit.JogPos,
                _selectedAxis.AxisName,
                velMmS:  _moveVelocityMmS,
                accMmS2: _moveAccelMmS2);
        }

        [RelayCommand(CanExecute = nameof(CanJog))]
        private async Task JogNegativeStart()
        {
            if (_selectedAxis == null) return;
            _selectedAxis.IsJogging = true;
            await SendAxisMotionAsync(
                P.AxisMotionCMD.Types.Unit.JogNeg,
                _selectedAxis.AxisName,
                velMmS:  _moveVelocityMmS,
                accMmS2: _moveAccelMmS2);
        }

        [RelayCommand(CanExecute = nameof(CanSendAxisMotionCommand))]
        private async Task JogStop()
        {
            if (_selectedAxis == null) return;
            _selectedAxis.IsJogging = false;
            await SendAxisControlAsync(P.AxisControlCMD.Types.Unit.StopAxis, _selectedAxis.AxisName);
        }

        #endregion

        #region Commands — Jog enable toggle

        [RelayCommand(CanExecute = nameof(CanSendAxisMotionCommand))]
        private void ToggleJogEnable()
        {
            if (_selectedAxis == null) return;

            _selectedAxis.IsJogEnabled = !_selectedAxis.IsJogEnabled;

            if (!_selectedAxis.IsJogEnabled && _selectedAxis.IsJogging)
            {
                _selectedAxis.IsJogging = false;
                _ = SendAxisControlAsync(P.AxisControlCMD.Types.Unit.StopAxis, _selectedAxis.AxisName);
            }

            JogPositiveStartCommand.NotifyCanExecuteChanged();
            JogNegativeStartCommand.NotifyCanExecuteChanged();
        }

        #endregion

        #region Command — Navigation

        [RelayCommand]
        private void Back() => _nav.NavigateTo("GantryModule");

        #endregion

        #region CanExecute guards

        private bool CanSendCommand()          => IsConnected && !_isBusy;
        private bool CanSendAxisMotionCommand() => IsConnected && !_isBusy && (_selectedAxis?.IsServoOn ?? false);
        private bool CanJog()                  => CanSendAxisMotionCommand() && (_selectedAxis?.IsJogEnabled ?? false);

        #endregion

        #region Private gRPC send helpers

        private async Task<P.CommandReply> SendAxisControlAsync(
            P.AxisControlCMD.Types.Unit unit, string targetAxis)
        {
            _isBusy = true;
            NotifyCommandsCanExecuteChanged();
            try
            {
                var reply = await _grpc.SendCommandAsync(GrpcCommandHelper.AxisControl(unit, targetAxis));
                _lastCommandStatus = reply.Ok
                    ? $"[OK] {unit} -> {targetAxis}"
                    : $"[FAIL] {unit} -> {targetAxis}: {reply.ErrorMessage}";
                return reply;
            }
            catch (Exception ex)
            {
                _lastCommandStatus = $"[ERR] {unit} -> {targetAxis}: {ex.Message}";
                return new P.CommandReply { Ok = false, ErrorMessage = ex.Message };
            }
            finally
            {
                _isBusy = false;
                NotifyCommandsCanExecuteChanged();
            }
        }

        private async Task<P.CommandReply> SendAxisMotionAsync(
            P.AxisMotionCMD.Types.Unit unit, string targetAxis,
            double posMm = 0, double deltaMm = 0, double velMmS = 0, double accMmS2 = 0)
        {
            _isBusy = true;
            NotifyCommandsCanExecuteChanged();
            try
            {
                var reply = await _grpc.SendCommandAsync(
                    GrpcCommandHelper.AxisMotion(unit, targetAxis, posMm, deltaMm, velMmS, accMmS2));
                _lastCommandStatus = reply.Ok
                    ? $"[OK] {unit} -> {targetAxis}"
                    : $"[FAIL] {unit} -> {targetAxis}: {reply.ErrorMessage}";
                return reply;
            }
            catch (Exception ex)
            {
                _lastCommandStatus = $"[ERR] {unit} -> {targetAxis}: {ex.Message}";
                return new P.CommandReply { Ok = false, ErrorMessage = ex.Message };
            }
            finally
            {
                _isBusy = false;
                NotifyCommandsCanExecuteChanged();
            }
        }

        private void NotifyCommandsCanExecuteChanged()
        {
            ToggleServoCommand.NotifyCanExecuteChanged();
            HomeAxisCommand.NotifyCanExecuteChanged();
            StopAxisCommand.NotifyCanExecuteChanged();
            ResetFaultCommand.NotifyCanExecuteChanged();
            SubmitMoveCommand.NotifyCanExecuteChanged();
            JogPositiveStartCommand.NotifyCanExecuteChanged();
            JogNegativeStartCommand.NotifyCanExecuteChanged();
            JogStopCommand.NotifyCanExecuteChanged();
            ToggleJogEnableCommand.NotifyCanExecuteChanged();
        }

        #endregion

        #region IDisposable

        public void Dispose()
        {
            _grpc.StatusReceived -= OnStatusReceived;
            _grpc.StateChanged   -= OnGrpcStateChanged;
            _subscriptionCts?.Cancel();
            _subscriptionCts?.Dispose();
        }

        #endregion
    }

    #endregion
}
