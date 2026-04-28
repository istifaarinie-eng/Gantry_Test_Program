using GreatechApp.ModuleComponent.Motor.ViewModels;
using System.Windows.Controls;

namespace GreatechApp.ModuleComponent.Motor
{
    #region GantryModulePage

    /// <summary>
    /// Interaction logic for GantryModulePage.xaml.
    /// All navigation and status bindings are owned by
    /// <see cref="GantryModulePageViewModel"/>. This code-behind only wires the DataContext.
    /// </summary>
    public partial class GantryModulePage : Page
    {
        /// <summary>
        /// Creates the page and assigns the injected ViewModel as the DataContext.
        /// </summary>
        public GantryModulePage(GantryModulePageViewModel viewModel)
        {
            InitializeComponent();
            DataContext = viewModel;
        }
    }

    #endregion
}