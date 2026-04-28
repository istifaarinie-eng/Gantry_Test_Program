using System;
using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Input;
using System.Windows.Media;
using GreatechApp.ModuleComponent.Motor.ViewModels;

namespace GreatechApp.ModuleComponent.Motor.Pages
{
    #region GantryAxisPage

    /// <summary>
    /// Code-behind for the gantry axis page.
    /// Keeps view wiring minimal and forwards mouse-driven jog actions to the ViewModel.
    /// </summary>
    public partial class GantryAxisPage : Page
    {
        private GantryAxisViewModel Vm => (GantryAxisViewModel)DataContext;

        #region Constructor

        public GantryAxisPage(GantryAxisViewModel viewModel)
        {
            InitializeComponent();
            DataContext = viewModel;

            Loaded   += (_, _) => viewModel.OnLoaded();
            Unloaded += (_, _) => viewModel.OnUnloaded();
        }

        // ?? Jog mouse events (code-behind — PreviewMouseDown/Up require
        //    physical mouse tracking that ICommand cannot do reliably) ?

        private void JogPositiveButton_MouseDown(object sender, MouseButtonEventArgs e)
        {
            if (Vm.JogPositiveStartCommand.CanExecute(null))
                Vm.JogPositiveStartCommand.Execute(null);
        }

        private void JogNegativeButton_MouseDown(object sender, MouseButtonEventArgs e)
        {
            if (Vm.JogNegativeStartCommand.CanExecute(null))
                Vm.JogNegativeStartCommand.Execute(null);
        }

        private void JogButton_MouseUp(object sender, MouseButtonEventArgs e)
        {
            if (Vm.JogStopCommand.CanExecute(null))
                Vm.JogStopCommand.Execute(null);
        }

        private void JogButton_MouseLeave(object sender, MouseEventArgs e)
        {
            if (Vm.JogStopCommand.CanExecute(null))
                Vm.JogStopCommand.Execute(null);
        }

        private void AbsSwitcher_Click(object sender, RoutedEventArgs e)
            => Vm.IsMoveAbsolute = true;

        private void RelSwitcher_Click(object sender, RoutedEventArgs e)
            => Vm.IsMoveAbsolute = false;

        #endregion
    }

    #endregion

    #region File-Local Converters

    /// <summary>
    /// Returns true when the two objects are NOT the same reference.
    /// Used to disable the axis card that is currently selected.
    /// </summary>
    public sealed class NotSameInstanceConverter : IMultiValueConverter
    {
        public static readonly NotSameInstanceConverter Instance = new();

        public object Convert(object[] values, Type targetType, object parameter, CultureInfo culture)
            => values.Length == 2 && !ReferenceEquals(values[0], values[1]);

        public object[] ConvertBack(object value, Type[] targetTypes, object parameter, CultureInfo culture)
            => throw new NotSupportedException();
    }

    /// <summary>
    /// Converts the absolute/relative mode flag into the selected index used by the switcher.
    /// True maps to 0 (Absolute) and false maps to 1 (Relative).
    /// </summary>
    public sealed class BoolToIndexConverter : IValueConverter
    {
        public static readonly BoolToIndexConverter Instance = new();

        public object Convert(object value, Type targetType, object parameter, CultureInfo culture)
            => value is true ? 0 : 1;

        public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture)
            => value is int i && i == 0;
    }

    /// <summary>
    /// Inverts a boolean value.
    /// Used to drive the REL ToggleButton from IsMoveAbsolute.
    /// </summary>
    public sealed class InvertBoolConverter : IValueConverter
    {
        public static readonly InvertBoolConverter Instance = new();

        public object Convert(object value, Type targetType, object parameter, CultureInfo culture)
            => value is bool b && !b;

        public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture)
            => value is bool b && !b;
    }

    /// <summary>
    /// Converts a "#RRGGBB" hex string to a <see cref="SolidColorBrush"/>.
    /// Used to drive the gantry badge background from AccentHex.
    /// </summary>
    public sealed class HexToBrushConverter : IValueConverter
    {
        public static readonly HexToBrushConverter Instance = new();

        public object Convert(object value, Type targetType, object parameter, CultureInfo culture)
        {
            try
            {
                var hex = (value as string ?? string.Empty).Trim();
                if (!hex.StartsWith('#')) hex = "#" + hex;
                var color = (Color)ColorConverter.ConvertFromString(hex);
                return new SolidColorBrush(color);
            }
            catch
            {
                return new SolidColorBrush(Colors.Gray);
            }
        }

        public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture)
            => throw new NotSupportedException();
    }

    #endregion
}
