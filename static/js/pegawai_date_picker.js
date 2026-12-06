document.addEventListener("DOMContentLoaded", function () {
    const input = document.getElementById("id_tanggal_masuk");

    if (!input || input.dataset.datePickerReady === "true") {
        return;
    }

    input.dataset.datePickerReady = "true";

    const wrapper = document.createElement("div");
    wrapper.className = "pegawai-date-picker";

    const day = document.createElement("select");
    const month = document.createElement("select");
    const year = document.createElement("input");

    day.setAttribute("aria-label", "Tanggal");
    month.setAttribute("aria-label", "Bulan");
    year.setAttribute("aria-label", "Tahun");

    day.innerHTML = '<option value="">Tanggal</option>';
    for (let i = 1; i <= 31; i++) {
        day.add(new Option(i, i));
    }

    month.innerHTML = '<option value="">Bulan</option>';
    [
        "Januari", "Februari", "Maret", "April",
        "Mei", "Juni", "Juli", "Agustus",
        "September", "Oktober", "November", "Desember"
    ].forEach((name, index) => {
        month.add(new Option(name, index + 1));
    });

    year.type = "number";
    year.placeholder = "Tahun";
    year.className = "vIntegerField";
    year.style.width = "110px";

    wrapper.append(day, month, year);
    input.insertAdjacentElement("afterend", wrapper);

    function readDate() {
        const value = input.value.trim();
        let match = value.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);

        if (match) {
            return {
                year: Number(match[1]),
                month: Number(match[2]),
                day: Number(match[3])
            };
        }

        match = value.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);

        if (match) {
            return {
                year: Number(match[3]),
                month: Number(match[1]),
                day: Number(match[2])
            };
        }

        const months = [
            "jan", "feb", "mar", "apr", "may", "jun",
            "jul", "aug", "sep", "oct", "nov", "dec"
        ];

        match = value.match(/^([a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$/i);

        if (match) {
            const monthIndex = months.indexOf(
                match[1].toLowerCase().slice(0, 3)
            );

            if (monthIndex !== -1) {
                return {
                    year: Number(match[3]),
                    month: monthIndex + 1,
                    day: Number(match[2])
                };
            }
        }

        return null;
    }

    function updateControls() {
        const date = readDate();

        if (!date) {
            day.value = "";
            month.value = "";
            year.value = "";
            return;
        }

        day.value = String(date.day);
        month.value = String(date.month);
        year.value = String(date.year);
    }

    function updateInput() {
        const d = Number(day.value);
        const m = Number(month.value);
        const y = Number(year.value);

        if (!d || !m || !y || !Number.isInteger(y)) {
            return;
        }

        const date = new Date(y, m - 1, d);

        if (
            date.getFullYear() !== y ||
            date.getMonth() !== m - 1 ||
            date.getDate() !== d
        ) {
            return;
        }

        input.value = [
            String(y).padStart(4, "0"),
            String(m).padStart(2, "0"),
            String(d).padStart(2, "0")
        ].join("-");

        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
    }

    day.addEventListener("change", updateInput);
    month.addEventListener("change", updateInput);
    year.addEventListener("change", updateInput);

    input.addEventListener("change", updateControls);
    updateControls();
});
