// Datos de Ejemplo
const currentUser = {
    name: "Admin",
    avatar: "https://randomuser.me/api/portraits/men/32.jpg",
    grants: [
        { id: 1, name: "Ana López", role: "Conyuge", date: "2024-05-20", avatar: "https://randomuser.me/api/portraits/women/44.jpg" },
        { id: 2, name: "Carlos Ruiz", role: "Hijo", date: "2024-05-15", avatar: "https://randomuser.me/api/portraits/men/22.jpg" }
    ]
};

// Cargar Autorizaciones del Usuario Admin
function loadUserGrants() {
    const container = document.getElementById('user-grants');
    currentUser.grants.forEach(user => {
        container.innerHTML += `
            <div class="user-grant-card">
                <div class="grant-user-info">
                    <img src="${user.avatar}" alt="${user.name}">
                    <div class="grant-details">
                        <h4>${user.name}</h4>
                        <p><i class="fas fa-user-tag"></i> ${user.role}</p>
                        <p class="grant-date"><i class="fas fa-calendar-alt"></i> ${user.date}</p>
                    </div>
                </div>
                <button class="cyber-button"><i class="fas fa-trash"></i> Revocar</button>
            </div>
        `;
    });
}

// Inicializar
document.addEventListener('DOMContentLoaded', () => {
    loadUserGrants();
    loadAuthorizedUsers(); // Funciones anteriores
    loadDeniedUsers();
    loadAlerts();
});