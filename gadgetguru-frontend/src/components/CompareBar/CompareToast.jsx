import { useCallback, useState } from "react";
import { Snackbar, Alert } from "@mui/material";

function CompareToast() {
  const [open, setOpen] = useState(false);

  const handleClose = useCallback((_, reason) => {
    if (reason === "clickaway") return;
    setOpen(false);
  }, []);

  return (
    <Snackbar
      open={open}
      autoHideDuration={3000}
      onClose={handleClose}
      anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
    >
      <Alert onClose={handleClose} severity="warning" sx={{ width: "100%" }}>
        Comparison updated.
      </Alert>
    </Snackbar>
  );
}

export default CompareToast;
