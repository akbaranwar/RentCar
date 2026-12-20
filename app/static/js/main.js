document.addEventListener("DOMContentLoaded", function () {
    const sidebar = document.getElementById("rcSidebar");
    const backdrop = document.getElementById("rcSidebarBackdrop");
    const toggleBtn = document.getElementById("rcSidebarToggle");

    if (sidebar && backdrop && toggleBtn) {
        const closeSidebar = () => {
            sidebar.classList.remove("show");
            backdrop.classList.remove("show");
        };

        toggleBtn.addEventListener("click", function () {
            sidebar.classList.toggle("show");
            backdrop.classList.toggle("show");
        });

        backdrop.addEventListener("click", closeSidebar);
    }

    // Pratinjau perhitungan durasi dan biaya sewa di formulir pengajuan penyewaan
    const rentalCalculator = document.getElementById("rcRentalCalculator");
    if (rentalCalculator) {
        const dailyRate = Number(rentalCalculator.dataset.dailyRate || "0");
        const startInput = document.getElementById("start_date");
        const endInput = document.getElementById("end_date");
        const durationOutput = document.getElementById("rcDurationPreview");
        const totalOutput = document.getElementById("rcTotalPreview");

        const formatRupiah = (val) => "Rp" + Number(val).toLocaleString("id-ID");

        const updateEstimate = () => {
            if (!startInput || !endInput || !startInput.value || !endInput.value) {
                durationOutput.textContent = "-";
                totalOutput.textContent = "Rp0";
                return;
            }
            const start = new Date(startInput.value + "T00:00:00");
            const end = new Date(endInput.value + "T00:00:00");
            const diffDays = Math.round((end - start) / (1000 * 60 * 60 * 24)) + 1;

            if (Number.isNaN(diffDays) || diffDays < 1) {
                durationOutput.textContent = "Tanggal tidak valid";
                totalOutput.textContent = "Rp0";
                return;
            }
            durationOutput.textContent = diffDays + " hari";
            totalOutput.textContent = formatRupiah(diffDays * dailyRate);
        };

        if (startInput && endInput) {
            startInput.addEventListener("change", updateEstimate);
            endInput.addEventListener("change", updateEstimate);
            updateEstimate();
        }
    }
});
