using System;
using System.Collections.ObjectModel;
using System.Linq;
using System.Windows;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using CommunityToolkit.Mvvm.Messaging;
using GreatechApp.Messages;
using GreatechApp.ModuleComponent.Motor.Config;
using GreatechApp.Services;
using Logic.Communication.Grpc;
using Logic.Communication.Grpc.Helpers;
using P = NXS_2025_002.Protos;

namespace GreatechApp.ModuleComponent.Motor.ViewModels
{
    #region GantryModulePageViewModel

    /// <summary>
    /// Coordinates the gantry faceplate overview page and keeps each faceplate
    /// updated from the latest gRPC machine status.
    /// </summary>
    public sealed partial class GantryModulePageViewModel : ObservableObject,
        IRecipient<MachineModeChangedMessage>,
        IDisposable
    {
        #region Dependencies

        private readonly INavigationService _nav;
        private readonly IMessenger _messenger;
        private readonly GrpcCommService _grpc;

        #endregion

        #region Page State

        // Faceplate collection shown on the module overview page
        public ObservableCollection<GantryFaceplateViewModel> Faceplates { get; } = [];

        [ObservableProperty]
        private string _pageStatusText = "Select a gantry to open its axis control panel.";

        #endregion

        #region Commands

        [RelayCommand]
        private void GoBack() => _nav.NavigateTo("Module");

        #endregion

        #region Constructor

        public GantryModulePageViewModel(
            INavigationService nav,
            IMessenger messenger,
            GrpcCommService grpc)
        {
            _nav = nav;
            _messenger = messenger;
            _grpc = grpc;
            _messenger.Register(this);

            AddFaceplate("LeftFront", nav, index: "Gantry 1");
            AddFaceplate("LeftRear", nav, index: "Gantry 3");
            AddFaceplate("RightFront", nav, index: "Gantry 2");
            AddFaceplate("RightRear", nav, index: "Gantry 4");

            _grpc.StatusReceived += OnStatusReceived;
        }

        #endregion

        #region Message Handlers

        public void Receive(MachineModeChangedMessage message)
        {
            Application.Current?.Dispatcher?.Invoke(() =>
            {
                foreach (var fp in Faceplates)
                    fp.NotifyModeChanged();
            });
        }

        #endregion

        #region Lifecycle

        public void Dispose()
        {
            _grpc.StatusReceived -= OnStatusReceived;
            _messenger.Unregister<MachineModeChangedMessage>(this);
        }

        #endregion

        #region Status Updates

        private void OnStatusReceived(P.MachineStatus status)
        {
            var gantry = status.Gantry;
            if (gantry == null) return;

            bool gantryReady = GrpcStatusHelper.GantryIsReady(status);
            bool gantryFault = GrpcStatusHelper.GantryHasFault(status);
            bool gantryInterlocksOk = GrpcStatusHelper.GantryInterlocksOk(status);

            Application.Current?.Dispatcher?.Invoke(() =>
            {
                foreach (var fp in Faceplates)
                {
                    if (!GantryAxisConfig.Registry.TryGetValue(fp.RouteKey, out var cfg))
                        continue;

                    // A per-gantry fault is present if any of its own axes carry a non-zero fault_code.
                    bool axisHasFault = gantry.Axes
                        .Any(a => cfg.AxisNames.Contains(a.AxisName, StringComparer.OrdinalIgnoreCase)
                               && a.FaultCode != 0);

                    fp.IsReady = gantryReady && !axisHasFault;
                    fp.HasFault = gantryFault || axisHasFault;
                    fp.IsSafetyOk = gantryInterlocksOk;
                }
            });
        }

        #endregion

        #region Helpers

        private void AddFaceplate(string routeKey, INavigationService nav, string index)
        {
            if (!GantryAxisConfig.Registry.TryGetValue(routeKey, out var cfg))
                return;

            Faceplates.Add(new GantryFaceplateViewModel(
                title: BuildTitle(cfg.DisplayName),
                gantryIndex: index,
                badge: cfg.Badge,
                routeKey: routeKey,
                nav: nav,
                isReady: false,
                hasFault: false,
                isSafetyOk: true));
        }

        private static string BuildTitle(string displayName) =>
            displayName
                .Replace(" Axis", string.Empty, StringComparison.OrdinalIgnoreCase)
                .ToUpperInvariant();

        #endregion
    }

    #endregion
}

