using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using GreatechApp.Services;

namespace GreatechApp.Navigation.Module
{
    #region ModuleMainViewModel

    /// <summary>
    /// ViewModel for the module overview page.
    /// Exposes navigation commands that route to each hardware module sub-page.
    /// </summary>
    public sealed partial class ModuleMainViewModel : ObservableObject
    {
        #region Dependencies

        private readonly INavigationService _nav;

        #endregion

        #region Constructor

        public ModuleMainViewModel(INavigationService nav)
        {
            _nav = nav;
        }

        #endregion

        #region Navigation Commands

        [RelayCommand]
        private void NavigateGantry() => _nav.NavigateTo("GantryModule");

        [RelayCommand]
        private void NavigateVacuum() => _nav.NavigateTo("VacuumModule");

        [RelayCommand]
        private void NavigateRobot() => _nav.NavigateTo("RobotModule");

        #endregion
    }

    #endregion
}
