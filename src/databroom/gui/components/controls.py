"""
Control buttons component for Databroom GUI.
"""

import streamlit as st
from databroom.core.debug_logger import debug_log
from databroom.gui.utils.i18n import t
from databroom.gui.utils.session import sync_history

def render_controls():
    """Render step back, reset, and reload control buttons."""
    col1, col2 = st.columns(2)
    
    with col1:
        _render_step_back_button()
    
    with col2:
        _render_reset_button()

def _render_step_back_button():
    """Render the step back button."""
    can_step_back = st.session_state.broom.can_step_back()
    
    if can_step_back:
        st.caption("⚠️ " + t("Undo last operation"))
    else:
        st.caption("ℹ️ " + t("No operations to undo"))
    
    if st.button(
        "↶ " + t("Step Back"),
        help=t("Undo last operation"), 
        use_container_width=True, 
        disabled=not can_step_back, 
        type="secondary", 
        key="step-back-btn"
    ):
        try:
            st.session_state.broom.step_back()
            sync_history()
            st.success("↶ " + t("Stepped back to previous state"))
            st.rerun()
        except ValueError as e:
            st.error(t("Cannot step back: {error}", error=e))

def _render_reset_button():
    """Render the reset to original button."""
    st.caption("⚠️ " + t("Reset all changes"))
    
    if st.button(
        "🔄 " + t("Reset to Original"),
        help=t("Reset DataFrame to original state"), 
        use_container_width=True, 
        type="secondary", 
        key="reset-btn"
    ):
        st.session_state.broom.reset()
        st.session_state.cleaning_history = []
        st.success("🔄 " + t("Reset to original state"))
        st.rerun()

def render_reload_button():
    """Render the reload Broom button (for new operations)."""
    st.caption("🔄 " + t("Reload with latest code"))
    
    if st.button(
        "⚡ " + t("Reload Broom"),
        help=t("Recreate Broom instance with latest operations"), 
        use_container_width=True, 
        key="reload-broom-btn"
    ):
        try:
            # Store current DataFrame state
            current_df = st.session_state.broom.get_df()
            
            # Recreate Broom instance with current data (Broom is already imported at module level)
            from databroom.core.broom import Broom
            # Keep the load report: the exported code still reads the original file (separator, ...)
            st.session_state.broom = Broom(current_df, load_report=st.session_state.broom.load_report)
            st.session_state.cleaning_history = []
            
            st.success("⚡ " + t("Broom reloaded with latest operations!"))
            st.info("💡 " + t("All new operations are now available"))
            st.rerun()
        except Exception as e:
            st.error(t("Error reloading Broom: {error}", error=e))