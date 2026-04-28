using GreatechApp.Services;
using System.Windows.Controls;

namespace GreatechApp.Navigation.Module
{
    #region ModuleMain

    /// <summary>
    /// Module overview page. All navigation is owned by <see cref="ModuleMainViewModel"/>.
    /// This code-behind only wires the DataContext.
    /// </summary>
    public partial class ModuleMain : Page
    {
        /// <summary>Creates the page and assigns the injected ViewModel as the DataContext.</summary>
        public ModuleMain(ModuleMainViewModel viewModel)
        {
            InitializeComponent();
            DataContext = viewModel;
        }
    }

    #endregion
}
