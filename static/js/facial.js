const facial = {
    videoElement: null,
    canvasElement: null,
    stream: null,
    mode: null, // 'login' o 'register'
    username: null,
    
    initLogin() {
        this.mode = 'login';
        this.initCamera('video', 'canvas', 'loading', 'instructions', 'captureBtn', 'facialModal');
    },
    
    initRegistration(username) {
        this.mode = 'register';
        this.username = username;
        this.initCamera('regVideo', 'regCanvas', 'regLoading', 'regInstructions', 'regCaptureBtn', 'facialRegModal');
    },
    
    initCamera(videoId, canvasId, loadingId, instructionsId, captureBtnId, modalId) {
        this.videoElement = document.getElementById(videoId);
        this.canvasElement = document.getElementById(canvasId);
        this.loadingElement = document.getElementById(loadingId);
        this.instructionsElement = document.getElementById(instructionsId);
        this.captureBtn = document.getElementById(captureBtnId);
        this.modal = document.getElementById(modalId);
        
        this.modal.style.display = 'flex';
        this.loadingElement.style.display = 'block';
        this.instructionsElement.textContent = 'Iniciando cámara...';
        
        navigator.mediaDevices.getUserMedia({ video: true })
            .then(stream => {
                this.stream = stream;
                this.videoElement.srcObject = stream;
                this.videoElement.style.display = 'block';
                this.loadingElement.style.display = 'none';
                this.instructionsElement.textContent = 'Por favor, coloca tu rostro frente a la cámara';
                this.captureBtn.disabled = false;
            })
            .catch(err => {
                console.error("Error al acceder a la cámara: ", err);
                this.instructionsElement.textContent = 'Error al acceder a la cámara. Por favor, asegúrate de haber dado los permisos necesarios.';
                this.loadingElement.style.display = 'none';
            });
        
        // Configurar botón de cancelar
        const cancelButton = document.getElementById(modalId.replace('facial', 'cancelFacial'));
        if (cancelButton) {
            cancelButton.onclick = () => {
                this.closeCamera();
                this.modal.style.display = 'none';
            };
        }
        
        // Configurar botón de captura
        this.captureBtn.onclick = () => {
            this.captureFace();
        };
    },
    
    captureFace() {
        this.instructionsElement.textContent = 'Procesando imagen...';
        this.captureBtn.disabled = true;
        
        // Capturar imagen del video
        const context = this.canvasElement.getContext('2d');
        this.canvasElement.width = this.videoElement.videoWidth;
        this.canvasElement.height = this.videoElement.videoHeight;
        context.drawImage(this.videoElement, 0, 0, this.canvasElement.width, this.canvasElement.height);
        
        // Convertir a blob y enviar al servidor
        this.canvasElement.toBlob(async (blob) => {
            try {
                let response;
                if (this.mode === 'login') {
                    const username = document.getElementById('username').value;
                    response = await auth.loginFace(username, blob);
                } else {
                    response = await auth.registerFace(this.username, blob);
                }
                
                if (response.success) {
                    this.instructionsElement.textContent = response.message;
                    setTimeout(() => {
                        this.closeCamera();
                        this.modal.style.display = 'none';
                        alert(response.message);
                        if (this.mode === 'login') {
                            window.location.href = '/indexAdmin';
                        }
                    }, 1000);
                } else {
                    this.instructionsElement.textContent = response.message;
                    this.captureBtn.disabled = false;
                }
            } catch (error) {
                this.instructionsElement.textContent = 'Error al procesar la imagen';
                this.captureBtn.disabled = false;
            }
        }, 'image/jpeg', 0.95);
    },
    
    closeCamera() {
        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.videoElement.srcObject = null;
        }
        this.videoElement.style.display = 'none';
    }
};
