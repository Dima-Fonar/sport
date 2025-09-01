document.addEventListener('DOMContentLoaded', function() {
    // Автоматическое скрытие уведомлений через 5 секунд
    setTimeout(function() {
        const alerts = document.querySelectorAll('.alert');
        alerts.forEach(alert => {
            new bootstrap.Alert(alert).close();
        });
    }, 5000);

    // Валидация уникальности мест для покера и дартса
    const form = document.getElementById('results-form');
    if (form) {
        form.addEventListener('submit', function(event) {
            const selects = document.querySelectorAll('.place-select');
            const usedPlaces = [];
            let isValid = true;

            selects.forEach(select => {
                const value = select.value;
                if (value && usedPlaces.includes(value)) {
                    isValid = false;
                    alert('Места должны быть уникальными!');
                    select.classList.add('is-invalid');
                } else if (value) {
                    usedPlaces.push(value);
                    select.classList.remove('is-invalid');
                }
            });

            if (!isValid) {
                event.preventDefault();
            }
        });
    }
});